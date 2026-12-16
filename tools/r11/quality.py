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


def legacy_positions(first, second):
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


def position_checks(first, second, policy):
    from tools.r11 import decisions
    from tools.r11.review import payment, receipt
    from tools.r11.variants import inputs

    responses = []
    with closing(sqlite3.connect(policy.path)) as money:
        for alternate, panel in enumerate((first, second)):
            jobs, docs = inputs(policy, bool(alternate))
            if panel["manifest"] != key([jobs, binding()]):
                raise ValueError("unbound position tests")
            group = []
            for job, doc, row in zip(jobs, docs, panel["cases"], strict=True):
                status, a, _ = receipt(money, job["job"])
                if status not in ("ok", "invalid"):
                    raise ValueError("missing position payment")
                summary = dict(job, role="error")
                if a:
                    router.validate(json.dumps(a), doc["lines"])
                    summary.update(role=a["role"], **{k: a[k]["label"] for k in router.TOOLS})
                if summary != row:
                    raise ValueError("position response mismatch")
                group.append((a, doc, payment(money, job["job"])))
            responses.append(group)
    evidence = []
    for (a, doc, pa), (b, other, pb) in zip(*responses, strict=True):
        if doc["lines"] != other["lines"]:
            raise ValueError("position context mismatch")
        # Both paid variants are full cards, not facts-1 responses. Re-run
        # selection and adjudication before looking up any expected outputs.
        why = decisions.reasons(doc["lines"], a)
        value, claims, audit = decisions.decide(a, doc["lines"], b if why else None)
        if value:
            router.validate(json.dumps(value), doc["lines"])
        evidence.append(
            dict(
                inputs=key([doc, other]),
                responses=key([a, b, pa, pb]),
                value=value,
                claims=claims,
                why=why,
                audit=audit,
            )
        )
    # Expected classes are used strictly AFTER resolving both operations.
    cases = []
    for row, entry in zip(first["cases"], evidence, strict=True):
        i = row["case"]
        a = entry["value"]
        expected = {5: ("mention", "absent"), 6: ("comparison", "comparison")}.get(
            i, ("absent", "absent")
        )
        actual = tuple(a[k]["label"] for k in ("claude", "codex")) if a else ()
        cases.append(
            dict(
                case=i,
                pos=row["pos"],
                correct=bool(a and a["role"] == CASES[i][1]),
                tools=actual,
                valid=actual == expected,
                proof=key(entry),
            )
        )
    return dict(
        correct=sum(x["correct"] for x in cases),
        n=len(cases),
        cases=cases,
        toolErrors=[[x["case"], x["pos"]] for x in cases if not x["valid"]],
        digest=key([first, second, evidence, decisions.version()]),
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


def proof(entry):
    """Review notes bind the whole card and the exact source spans, including secondary claims."""
    a = entry["value"]
    spans = {}
    if a:
        for field in ("purpose", "roleEvidence"):
            if a[field]:
                spans[field] = a[field]
        for field in ("tasks", "technology", "directions", "interactions"):
            for j, c in enumerate(a[field]):
                spans[field + str(j)] = c
        for tool, claims in entry["claims"].items():
            for kind, c in claims.items():
                spans[tool + "." + kind] = c
    return dict(decision=key(entry), fields={k: key(v) for k, v in spans.items()})


def grounded(root, inventory, freeze):
    from tools.r11.unseen import read

    if not (root / "evidence-review.json").exists():
        return False, None
    review = read(root, "evidence-review")
    if review["freeze"] != key(freeze) or not review["reviewer"] or review["at"] <= freeze["at"]:
        raise ValueError("unbound grounding review")
    if set(review["cases"]) != set(inventory):
        return False, key(review)
    for i, expected in inventory.items():
        note = review["cases"][i]
        if note["proof"] != expected or not note["note"].strip():
            raise ValueError("unbound citation review")
    return all(not row["rejections"] for row in review["cases"].values()), key(review)


def preflight(root):
    """Recompute admission prerequisites before materializing any new panel."""
    from tools.r11 import claims, decisions, review, unseen
    from tools.r11.registry import audits, job_key
    from tools.r11.unseen import read

    policy = Policy(root)
    cfg = dict(policy.settings(read(root, "probe")["dimensions"]), decision=decisions.version())
    notes = audits(root)
    pilot = read(root, "pilot")
    if key(pilot) != "234239565e907a3d32802a8157c37dda4a9f2a0487bb9043768f94d56802090d":
        raise ValueError("changed pilot")
    required = read(root, "challenges")["ids"]
    if (
        key(dict(ids=required))
        != "8ac97847fa4583a83547d5f99bfa997f608a6efa312cace580ff2a2ffd0829e8"
    ):
        raise ValueError("changed challenges")
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path)) as money,
    ):
        for panel, ids in (("pilot", pilot["ids"]), ("challenges", required)):
            count = pairs = 0
            for i in ids:
                d = read_doc(root, i)
                if not d["lines"]:
                    continue
                count += 1
                if db.execute("select hidden from project where id=?", (i,)).fetchone() != (
                    0,
                ) or i in read(root, "state/public/revoked"):
                    raise ValueError("withdrawn")
                entry = review.resolve(db, money, root, d, cfg)
                vector = lookup(db, i, d, "embedding", cfg)
                paid = review.receipt(money, job_key(i, d, "embedding", cfg))[1]
                if not entry or not entry["value"]:
                    continue
                if not claims.filter_card(entry, notes.get(str(i)))[1]:
                    raise ValueError("unresolved mandatory claims")
                if (
                    vector
                    and paid
                    and all(abs(x - y) <= 1e-12 for x, y in zip(vector[0], paid, strict=True))
                ):
                    pairs += 1
            if count != (95 if panel == "pilot" else 2) or pairs < 0.98 * count:
                raise ValueError("incomplete pilot or challenges")
        seen = unseen.exclusions(root)
        stamp = read(root, "excluded-r113")["at"]
        if any(
            i not in seen
            for (i,) in money.execute(
                "select distinct repo from usage join charges using(job) where stamp<=?", (stamp,)
            )
        ):
            raise ValueError("incomplete exclusions")
        bound = read(root, "control-bound")["maximum"]
        if (root / "freeze-r113.json").exists():
            frozen = read(root, "freeze-r113")
            jobs = read(root, "jobs-" + frozen["plans"]["unseen"])
            if key(jobs) != frozen["plans"]["unseen"]:
                raise ValueError("different manifest")
            from tools.r11.trial import remaining

            bound = remaining(jobs, {j for (j,) in money.execute("select job from charges")})
        used = sum(c + h for _, _, _, c, h in policy.usage())
        if (bound <= 0 and not (root / "freeze-r113.json").exists()) or used + bound > 50_000_000:
            raise ValueError("unfunded control")
    positions = position_checks(read(root, "variations"), read(root, "variations-review"), policy)
    if positions["correct"] != 40 or positions["toolErrors"]:
        raise ValueError("position test failed")
    ranking = evaluate(root, read(root, "grades"), 0.55, 0.999)
    dense = ranking["dense"]
    if dense["comparable"] + dense["noMatch"] < 30 or dense["ndcg"] < max(
        ranking[k]["ndcg"] for k in ("sparse", "tags")
    ):
        raise ValueError("retrieval failed")


def measure(root):
    if (root / "r118-panel.json").exists():
        from tools.r11 import binary

        return binary.measure(root)
    if (root / "r117-panel.json").exists():
        from tools.r11 import extended

        return extended.measure(root)
    if (root / "r116-freeze.json").exists():
        from tools.r11.assessment import measure as final_measure

        return final_measure(root)
    if (root / "r115-freeze.json").exists():
        from tools.r11.study import measure as revised

        return revised(root)
    if (root / "flash-plan.json").exists():
        from tools.r11.flash_gate import measure as flash_measure

        return flash_measure(root, ready=not (root / "flash-study.json").exists())
    from tools.r11 import claims, decisions, review, trial
    from tools.r11.registry import job_key
    from tools.r11.unseen import LABELS, PANEL, draw, full, read

    freeze = trial.registration(root)
    panel = read(root, PANEL)
    labels = read(root, LABELS)
    final_review = read(root, "final-review-r113")
    refs = labels["cases"]
    pilot = read(root, "pilot")
    thresholds = read(root, "thresholds")
    if (
        freeze["contract"] != trial.contract(root)
        or final_review["freeze"] != key(freeze)
        or len(refs) < 60
        or panel != draw(root)
        or labels["at"] >= freeze["at"]
        or labels["panel"] != key(panel)
        or panel["ids"] != [x["id"] for x in refs]
        or not set(CLASSES) <= set(x["role"] for x in refs)
        or pilot["original"] != PILOT
        or len(set(pilot["ids"])) != 100
        or thresholds != dict(threshold=0.55, duplicate=0.999, intersectionFloor=0.6, cluster=0.6)
    ):
        raise ValueError("invalid blind control")
    for x in refs:
        d = read_doc(root, x["id"])
        raw = dict(full(root, d))
        if (
            x["source"] != d["source"]
            or not x["cites"]
            or not all(e["quote"] and e["quote"] in raw.get(e["line"], "") for e in x["cites"])
        ):
            raise ValueError("control evidence missing")
    policy = Policy(root)
    config = dict(policy.settings(read(root, "probe")["dimensions"]), decision=decisions.version())
    old = {r["id"]: r for r in read(root, "control")}
    output = {}
    inventory = {}
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path)) as money,
    ):
        for name, ids in [
            ("pilot", pilot["ids"]),
            ("heldout", panel["ids"]),
            ("challenges", read(root, "challenges")["ids"]),
        ]:
            rows = []
            for i in ids:
                d = read_doc(root, i)
                if old[i]["input"] != d["source"]:
                    raise ValueError("changed input")
                if not d["lines"]:
                    continue
                entry = review.resolve(db, money, root, d, config)
                a = entry["value"] if entry else None
                vector = lookup(db, i, d, "embedding", config)
                _, paid, at = review.receipt(money, job_key(i, d, "embedding", config))
                if (
                    bool(vector) != bool(paid)
                    or vector
                    and any(abs(x - y) > 1e-12 for x, y in zip(vector[0], paid, strict=True))
                ):
                    raise ValueError("vector receipt mismatch")
                if name == "heldout" and any(
                    t and t <= freeze["at"]
                    for t in (at, (entry or {}).get("stamp"), (entry or {}).get("secondAt"))
                ):
                    raise ValueError("control contamination")
                visible = db.execute("select hidden from project where id=?", (i,)).fetchone() == (
                    0,
                )
                verified = False
                if a and visible:
                    note = final_review["cases"][str(i)]
                    if note["at"] <= max(freeze["at"], entry.get("secondAt") or "", entry["stamp"]):
                        raise ValueError("stale claim review")
                    verified = claims.filter_card(entry, note)[1]
                pair = bool(
                    visible
                    and vector
                    and a
                    and verified
                    and all(a[t]["label"] != "insufficient" for t in router.TOOLS)
                )
                if a and visible:
                    inventory[str(i)] = verified
                rows.append(
                    dict(
                        id=i,
                        old=old[i]["role"],
                        role=a["role"] if a and visible else "error",
                        vector=bool(vector and visible),
                        pair=pair,
                        source=d["source"],
                        proof=key(
                            [
                                entry,
                                vector,
                                review.payment(money, job_key(i, d, "embedding", config)),
                            ]
                        ),
                        before=(entry or {}).get("before", "error"),
                        why=(entry or {}).get("why", []),
                    )
                )
            output[name] = dict(
                eligible=len(rows),
                pairs=sum(x["pair"] for x in rows),
                vectors=sum(x["vector"] for x in rows),
                decisions=rows,
            )
        charges = money.execute("""select phase,status,count(*),sum(coalesce(cost,0)),
             sum(case when cost is null then held else 0 end) from charges
             where phase='pilot' group by phase,status order by status""").fetchall()
    results = {x["id"]: x for x in output["heldout"]["decisions"]}
    for field in ("old", "before", "role"):
        output[field] = metrics([(x["role"], results[x["id"]][field]) for x in refs])
    output["previousUnknown"] = metrics(
        [(x["role"], results[x["id"]]["role"]) for x in refs if old[x["id"]]["role"] == "unknown"]
    )
    output["unclear"] = [results[x["id"]] for x in refs if x["role"] == "unknown"]
    position = position_checks(read(root, "variations"), read(root, "variations-review"), policy)
    grades = read(root, "grades")
    ranking = evaluate(root, grades, thresholds["threshold"], thresholds["duplicate"])
    retrieval = {
        k: {field: v for field, v in r.items() if field != "rows"} for k, r in ranking.items()
    }
    cost = sum(r[3] + r[4] for r in charges)
    checked = (
        bool(inventory) and set(final_review["cases"]) == set(inventory) and all(inventory.values())
    )
    review_hash = key(final_review)
    checks = dict(
        tools=not position["toolErrors"],
        positions=position["correct"] == position["n"] == 40,
        pilotPairs=output["pilot"]["pairs"] >= 0.98 * output["pilot"]["eligible"] > 0,
        controlPairs=output["heldout"]["pairs"] >= 0.98 * len(refs),
        budget=0 < cost <= 50_000_000 and not any(r[1] == "pending" for r in charges),
        roles=output["role"]["accuracy"] >= 0.9,
        macro=output["role"]["macroF1"] >= 0.8,
        resolved=output["previousUnknown"]["accuracy"] >= 0.85,
        retrieval=retrieval["dense"]["ndcg"]
        >= max(retrieval[k]["ndcg"] for k in ("sparse", "tags"))
        and retrieval["dense"]["comparable"] + retrieval["dense"]["noMatch"] >= 30,
        grounding=checked,
    )
    checks["pairs"] = checks["controlPairs"] and checks["pilotPairs"]
    return dict(
        **output,
        charges=charges,
        costUpper=cost,
        retrieval=retrieval,
        checks=checks,
        passed=all(checks.values()),
        binding=binding(),
        decision=config["decision"],
        artifacts=key(inventory),
        freeze=key(freeze),
        position=position,
        thresholds=thresholds,
        dimensions=config["dimensions"],
        labels=key(labels),
        grades=key(grades),
        pilotHash=key(pilot),
        review=review_hash,
    )


def require(root, sha):
    gate = measure(root)
    if not gate["passed"] or key(gate) != sha:
        raise ValueError("failed or changed quality decision")
    return gate


def verify_release(root, meta):
    from tools.r11 import flash
    from tools.r11.pricing import FLASH

    gatefile = Path(root) / "admission.json"
    if not gatefile.exists():
        return False
    gate = require(Path(root) / "acceptance", json.loads(gatefile.read_bytes())["quality"])
    return (
        meta.get("binding") == gate["binding"]
        and meta.get("decision") == gate["decision"]
        and meta["dimensions"] == gate["dimensions"]
        and meta["analysis"]
        == (FLASH["analysis"] if gate["decision"] == flash.VERSION else probe_config("analysis"))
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
    dest = "quality-r114.json" if (root / "flash-plan.json").exists() else "quality-r113.json"
    if (root / "r115-freeze.json").exists():
        dest = "quality-r115.json"
    for tag in ("r116", "r117", "r118"):
        if (root / f"{tag}-freeze.json").exists():
            dest = f"quality-{tag}.json"
    save(root / dest, decision)
    print(key(decision), decision["checks"])
