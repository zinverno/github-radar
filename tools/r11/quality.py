"""Recompute the admission decision from pinned sources, receipts and blinded grades."""

import json
import os
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import save
from tools.r11.cases import CASES
from tools.r11.control import PILOT
from tools.r11.plan import binding, read_doc
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.registry import lookup
from tools.r11.retrieval import evaluate

CLASSES = ("primary", "auxiliary", "other")


def position_checks(first, second):
    expected = [(i, n) for i in range(len(CASES)) for n in (0, 6, 18, 70)]
    for batch in (first, second):
        jobs = [
            {k: row[k] for k in ("case", "pos", "job", "maximum", "tokens")}
            for row in batch["cases"]
        ]
        if [(r["case"], r["pos"]) for r in jobs] != expected or key([jobs, binding()]) != batch[
            "manifest"
        ]:
            raise ValueError("unbound position tests")
    correct = 0
    contradictions = []
    for a, b in zip(first["cases"], second["cases"], strict=True):
        r = b if a["role"] in ("unknown", "error") and b["role"] != "error" else a
        i = r["case"]
        correct += r["role"] == CASES[i][1]
        # These fixtures contain only a comparison and a contributor mention.
        tools = {5: ("mention", "absent"), 6: ("comparison", "comparison")}
        if (r.get("claude"), r.get("codex")) != tools.get(i, ("absent", "absent")):
            contradictions.append([i, r["pos"]])
    return dict(
        correct=correct, n=len(expected), toolErrors=contradictions, digest=key([first, second])
    )


def metrics(entries):
    counts = Counter((y, x) for y, x in entries if y in CLASSES)
    matrix = {y: {x: counts[y, x] for x in (*CLASSES, "unknown", "error")} for y in CLASSES}
    total = sum(counts.values())
    correct = sum(counts[y, y] for y in CLASSES)
    f1 = []
    for y in CLASSES:
        denom = sum(matrix[y].values()) + sum(matrix[x][y] for x in CLASSES)
        f1.append(2 * counts[y, y] / denom if denom else 0)
    return dict(
        n=total,
        correct=correct,
        accuracy=correct / total if total else 0,
        matrix=matrix,
        macroF1=sum(f1) / 3,
        falseOther=counts["primary", "other"] + counts["auxiliary", "other"],
    )


def measure(root):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    policy = Policy(root)
    probe = read("probe")
    if probe["binding"] != binding():
        raise ValueError("model not probed")
    config = policy.settings(probe["dimensions"])
    old = {r["id"]: r for r in read("control")}
    panel = read("fresh")
    labels = read("fresh-labels")
    pilot = read("pilot")
    if (
        pilot["original"] != PILOT
        or len(pilot["ids"]) != 100
        or labels["panel"] != key(panel)
        or len(set(panel["ids"])) != len(panel["ids"])
        or not set(CLASSES) <= {x["role"] for x in labels["cases"]}
        or panel["ids"] != [x["id"] for x in labels["cases"]]
        or len(set(panel["ids"])) < 60
        or set(panel["ids"]) & set(read("heldout")["ids"])
        or set(panel["ids"]) & set(pilot["ids"])
        or len(set(pilot["ids"])) != 100
        or sum(old[i]["role"] == "unknown" for i in panel["ids"]) < 30
    ):
        raise ValueError("invalid control")
    for x in labels["cases"]:
        d = read_doc(root, x["id"])
        if x["source"] != d["source"] or not any(
            n == x["line"] and x["quote"] in s for n, s in d["lines"]
        ):
            raise ValueError("control evidence missing")
    output = {}
    inventory = []
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path)) as money,
    ):
        for name, ids in [
            ("pilot", pilot["ids"]),
            ("heldout", panel["ids"]),
            ("challenges", read("challenges")["ids"]),
        ]:
            decisions = []
            for i in ids:
                d = read_doc(root, i)
                if old[i]["input"] != d["source"]:
                    raise ValueError("source changed")
                if not d["lines"]:
                    continue
                results = {op: lookup(db, i, d, op, config) for op in ("analysis", "embedding")}
                x = results["analysis"]
                row = dict(
                    id=i,
                    old=old[i]["role"],
                    role=x[0]["role"] if x else "error",
                    vector=bool(results["embedding"]),
                    source=d["source"],
                    reason=x[0]["reason"] if x else "technical",
                )
                if x:
                    row["line"] = (x[0]["roleEvidence"] or {}).get("line")
                    row["tools"] = {k: x[0][k]["label"] for k in router.TOOLS}
                    row["tasks"] = [v["label"] for v in x[0]["tasks"]]
                if name == "heldout" and x and x[1] < labels["at"]:
                    raise ValueError("control contamination")
                row["pair"] = all(results.values())
                inventory.append(key(results))
                decisions.append(row)
            output[name] = dict(
                eligible=len(decisions),
                pairs=sum(x["pair"] for x in decisions),
                vectors=sum(x["vector"] for x in decisions),
                decisions=decisions,
            )
        charges = money.execute("""select phase,status,count(*),sum(coalesce(cost,0)),
             sum(case when cost is null then held else 0 end) from charges
             where phase='pilot' group by phase,status order by status""").fetchall()
    lookup_rows = {x["id"]: x for x in output["heldout"]["decisions"]}
    for name in ("role", "old"):
        output[name] = metrics([(x["role"], lookup_rows[x["id"]][name]) for x in labels["cases"]])
    output["previousUnknown"] = metrics(
        [
            (x["role"], lookup_rows[x["id"]]["role"])
            for x in labels["cases"]
            if old[x["id"]]["role"] == "unknown"
        ]
    )
    thresholds = read("thresholds")
    ranking = evaluate(root, read("grades"), thresholds["threshold"], thresholds["duplicate"])
    retrieval = {
        k: {field: v for field, v in r.items() if field != "rows"} for k, r in ranking.items()
    }
    cost = sum(r[3] + r[4] for r in charges)
    review = read("reviewed") if (root / "reviewed.json").exists() else {}
    artifacts = key(inventory)
    position = position_checks(read("variations"), read("variations-review"))
    checks = dict(
        tools=not position["toolErrors"],
        pairs=all(output[k]["pairs"] >= 0.98 * output[k]["eligible"] for k in ("pilot", "heldout")),
        budget=0 < cost <= 50_000_000 and not any(r[1] == "pending" for r in charges),
        roles=output["role"]["accuracy"] >= 0.9,
        macro=output["role"]["macroF1"] >= 0.8,
        resolved=output["previousUnknown"]["accuracy"] >= 0.85,
        retrieval=retrieval["dense"]["ndcg"]
        >= max(retrieval[k]["ndcg"] for k in ("sparse", "tags"))
        and retrieval["dense"]["comparable"] + retrieval["dense"]["noMatch"] >= 30,
        grounding=review.get("artifacts") == artifacts
        and review.get("citationCoverage") == 1
        and review.get("fabricated") == 0
        and review.get("contributorConfusion") is False,
    )
    return dict(
        **output,
        charges=charges,
        costUpper=cost,
        retrieval=retrieval,
        checks=checks,
        passed=all(checks.values()),
        binding=binding(),
        artifacts=artifacts,
        position=position,
        thresholds=thresholds,
        reviewPrompt=key(router.REVIEW),
        dimensions=probe["dimensions"],
        labels=key(labels),
        grades=key(read("grades")),
        pilotHash=key(pilot),
        review=key(review),
    )


def require(root, sha):
    gate = measure(root)
    if not gate["passed"] or key(gate) != sha:
        raise ValueError("failed or changed quality decision")
    return gate


def verify_release(root, meta):
    gatefile = Path(root) / "admission.json"
    if not gatefile.exists():
        return False
    gate = require(Path(root) / "acceptance", json.loads(gatefile.read_bytes())["quality"])
    return (
        meta.get("binding") == gate["binding"]
        and meta["dimensions"] == gate["dimensions"]
        and meta["analysis"] == probe_config("analysis")
        and meta["index"] == probe_config("embedding")
        and all(meta[k] == v for k, v in gate["thresholds"].items())
    )


def probe_config(op):
    from tools.r11.pricing import CONFIG

    return CONFIG[op]


if __name__ == "__main__":
    os.umask(0o077)
    root = Path(sys.argv[1])
    decision = measure(root)
    save(root / "quality.json", decision)
    print(key(decision), decision["checks"])
