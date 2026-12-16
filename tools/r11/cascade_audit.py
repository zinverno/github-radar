"""Private, network-free R11.9 replay and de-identified evidence export."""

import hashlib
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from tools.r11 import assessment, binary, cascade, negative, risk, study
from tools.r11.acquire import save
from tools.r11.binary_metrics import LABELS
from tools.r11.cascade_stage import receipts_at_enrollment
from tools.r11.pricing import Policy
from tools.r11.publish import key, read_projection
from tools.r11.unseen import read


def history(root, p):
    signatures = read(root, "r119-semantic")
    votes = read(root, "r119-neighbors")
    panels = {}
    for tag in ("r117", "r118"):
        cases = read(root, tag + "-labels")["cases"]
        answers = assessment.results(
            root, p, [c["id"] for c in cases], read(root, tag + "-freeze")["at"], primary=True
        )
        ranks = [risk.rank(root, answers, signatures, v) for v in ({}, votes)]
        choices = [set(risk.select(r, 150, 20)) for r in ranks]
        rows = []
        for c in cases:
            i = c["id"]
            doc = study.source(root, i)
            s = str(i)
            answer = answers[s]
            hit = False
            if any(s in pick for pick in choices):
                spec = negative.request(
                    doc,
                    answer,
                    study.full(root, doc),
                    signatures.get(s, [0, []]),
                    p.count["analysis"],
                    "diagnostic",
                )
                hit = any(t[1] == ref["line"] for t in spec["packet"] for ref in c["cites"])
            rows.append(
                [
                    c["role"],
                    answer["first"],
                    doc["analysis_partial"],
                    s in choices[0],
                    s in choices[1],
                    hit,
                ]
            )
        panels[tag] = sorted(rows)
    return panels


def control(root, p, frozen):
    if not (root / "quality-r119.json").exists():
        return None
    gate = cascade.measure(root, p, frozen)
    if gate != read(root, "quality-r119"):
        raise ValueError("unverified control")
    decisions = read(root, "r119-pilot-0-final")
    previous = {row["id"] for row in read(root, "control") if row["role"] == "unknown"}
    values = []
    for case in read(root, "r119-labels")["cases"]:
        i = case["id"]
        d = study.source(root, i)
        row = decisions[str(i)]
        length = sum(len(t) for _, t in study.full(root, d))
        values.append(
            [
                case["role"],
                row["first"],
                row["final"],
                i in previous,
                d["analysis_partial"],
                "short" if length < 2500 else "medium" if length < 12000 else "long",
                row["review"]["status"],
            ]
        )
    return dict(gate=gate, rows=sorted(values))


def reconcile(root, money, frozen, data, gate):
    """Match every new reservation to a single planned job and its displayed outcome."""
    plan = binary.remaining_plan(root)
    remaining = {
        job: (phase, maximum, status, cost)
        for job, phase, maximum, status, cost in money.execute(
            "select job,phase,held,status,cost from charges where stamp>?", (frozen["at"],)
        )
    }
    records = {str(r["id"]): r for r in data["records"]}
    denied = set(map(str, read(root, "state/public/revoked")))
    if not records.keys().isdisjoint(denied):
        raise ValueError("published withdrawal")
    totals = {}
    seen = set()
    for phase in ("pilot", "initial") if gate["passed"] else ("pilot",):
        counts = Counter()
        for j, ids in enumerate(frozen["blocks"][phase]):
            rows = read(root, f"r119-{phase}-{j}-final")
            if set(ids) != rows.keys() or seen.intersection(ids):
                raise ValueError("changed block")
            seen.update(ids)
            if sum(bool(r["request"]) for r in rows.values()) > len(ids) * frozen["quota"] // 150:
                raise ValueError("block over quota")
            for s, d in rows.items():
                jobs = [("flash", plan[s]["jobs"]["analysis"], d["flashStatus"])]
                if d["request"]:
                    if d["first"] != "other":
                        raise ValueError("review of non-negative")
                    jobs.append(("pro", d["request"], d["review"]["status"]))
                for op, spec, status in jobs:
                    stage, amount, actual, cost = remaining.pop(spec["job"])
                    if (stage, amount, actual) != (phase, spec["maximum"], status):
                        raise ValueError("changed receipt")
                    counts[op] += 1
                    counts[op + "OK"] += status == "ok"
                    counts[op + "Paid"] += cost or 0
                    counts[op + "Held"] += amount if cost is None else 0
                if s in denied:
                    counts["withdrawn"] += 1
                    counts["withdrawnOK"] += d["flashStatus"] == "ok"
                    continue
                r = records[s]
                expected = LABELS.get(d["final"], "failed" if d["final"] == "error" else "ai")
                if phase == "pilot" and r["classification"] == "disputed":
                    counts["veto"] += 1
                elif expected != r["classification"] or d["source"] != r["classificationSource"]:
                    raise ValueError("inconsistent decision")
                elif d["final"] == "ai":
                    counts["aiOnly"] += 1
                    doc = study.source(root, int(s))
                    if doc["status"] == "author":
                        proof = r["basis"]["ai"]
                        if proof["quote"] not in dict(study.full(root, doc))[proof["line"]]:
                            raise ValueError("published evidence changed")
                        counts["outside"] += proof["line"] not in dict(doc["analysis_lines"])
        totals[phase] = dict(counts)
    if remaining or (gate["passed"] and seen != plan.keys()):
        raise ValueError("unaccounted requests")
    return totals


def evidence(root, prior=None):
    p = Policy(root, revised=True)
    before = p.usage()
    frozen = cascade.freeze(root, p)
    with receipts_at_enrollment(root, prior) as archive, closing(sqlite3.connect(p.path)) as money:
        if cascade.panel(archive, money, read(root, "r119-panel")["at"]) != read(
            root, "r119-panel"
        ):
            raise ValueError("selection cannot be reproduced")
        charges = money.execute(
            """select phase,count(*),sum(coalesce(cost,0)),
        sum(case when cost is null then held else 0 end) from charges
        where stamp>? group by phase""",
            (frozen["at"],),
        ).fetchall()
    history_rows = history(root, p)
    latest = control(root, p, frozen)
    data, _ = read_projection(root / "reranked")
    summary = data["summary"]
    if latest and summary.get("binaryProof") != key(latest["gate"]):
        raise ValueError("wrong projection")
    with closing(sqlite3.connect(p.path)) as money:
        operations = reconcile(root, money, frozen, data, latest["gate"]) if latest else {}
        paid, held = money.execute(
            "select sum(cost),sum(case when cost is null then held else 0 end) from charges"
        ).fetchone()
    samples = summary["statistics"]
    for entry in samples.values():
        entry.pop("languages", None)
        for group in (entry, entry["author"], entry["extended"]):
            group["binary"].pop("technologies", None)
    vectors = hashlib.sha256()
    with closing(sqlite3.connect(root / "state/store.db")) as db:
        for (record,) in db.execute(
            "select data from artifact where operation='router-embedding' order by id,cache_key"
        ):
            vectors.update(record.encode() if isinstance(record, str) else record)
    if before != p.usage():
        raise ValueError("ledger changed")
    clusters = Counter(x["cluster"] for x in data["records"] if x.get("cluster"))
    return dict(
        registration=key(frozen),
        method=frozen["binding"],
        previous=history_rows,
        discovery=read(root, "r119-diagnostic"),
        budget=frozen["budget"],
        charges=charges,
        operations=operations,
        ledger=dict(paid=paid, held=held),
        control=latest,
        statistics=samples,
        revision=data["version"],
        rules=summary["rules"],
        embeddings=vectors.hexdigest(),
        passages=summary["passages"]["count"],
        clusters=sum(n > 1 for n in clusters.values()),
        textCoverage=summary["textCoverage"],
        pairs={
            k: len({pair for r in data["records"] for pair in r[k]})
            for k in ("pairs", "automaticPairs")
        },
        areas=len(data["pages"]["all"]["areas"]),
        semanticAcross=summary["semanticAcross"],
        gaps=len(summary["gaps"]),
        priorGate=key(binary.measure(root)) if not charges else key(read(root, "quality-r118")),
    )


if __name__ == "__main__":
    with (
        patch("httpx.post", side_effect=AssertionError),
        patch("httpx.get", side_effect=AssertionError),
    ):
        report = evidence(Path(sys.argv[1]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
        save(Path(sys.argv[2]), report)
        print("verified", key(report))
