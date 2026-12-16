"""Verify the de-identified R11.4 arithmetic and checksums, never contact a service."""

import hashlib
import json
import sys
from pathlib import Path


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(folder):
    expected = {"R11_4.md", "evidence.json", "verify_r114.py"}
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    check(len(lines) == len(expected), "manifest size")
    for line in lines:
        digest, name = line.split("  ", 1)
        check(name in expected, "unexpected file")
        expected.remove(name)
        check(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, "changed file")
    e = json.loads((folder / "evidence.json").read_bytes())
    totals = e["catalog"]
    check(totals["a"] == totals["b"] == 3000, "cohorts")
    check(totals["a"] + totals["b"] - totals["both"] == totals["all"] == 5787, "union")
    c = e["coverage"]
    check(c["aVectors"] + c["bVectors"] - c["bothVectors"] == c["allVectors"] == 289, "index")
    check(
        c["embeddingTodo"] + c["allVectors"] == c["analysisHit"] + c["analysisTodo"] == 5767,
        "inputs",
    )
    checks = e["checks"]
    for group, n in (("pilot", 95), ("challenges", 2)):
        rows = e[group]
        check(
            len(rows) == n
            and all(0 <= required + optional <= fields for fields, required, optional in rows),
            "field count",
        )
        check(sum(not row[1] for row in rows) == e["results"][group]["pairs"], "grounded pairs")
    rows = e["pilot"] + e["challenges"]
    check(sum(r[0] for r in rows) == 1257 and sum(r[1] + r[2] for r in rows) == 207, "audit")
    check(checks["grounding"] == all(not r[1] for r in rows), "grounding")
    check(checks["pilotPairs"] == (e["results"]["pilot"]["pairs"] >= 94), "pilot")
    check(checks["challenges"] == (e["results"]["challenges"]["pairs"] == 2), "challenges")
    check(
        checks["positions"] and e["positions"] == 40 and checks["tools"] and e["tools"] == 80,
        "positions",
    )
    ranking = e["ranking"]
    dense = ranking["dense"]
    check(
        checks["retrieval"]
        and dense["comparable"] + dense["noMatch"] == 30
        and dense["ndcg"] >= max(ranking[m]["ndcg"] for m in ("sparse", "tags")),
        "retrieval",
    )
    costs = e["budget"]
    used = costs["prior"] + sum(costs["iterations"]) + costs["holds"]
    check(used == costs["upper"] and used <= 100_000_000 and checks["budget"], "pilot budget")
    check(c["analysisUpper"] + c["embeddingUpper"] == 577_542_399, "initial estimate")
    check(not all(checks.values()) and not e["drawn"] and not e["passed"], "admission")
    return dict(
        revision=e["revision"], initial=False, blind=False, pilotRemaining=100_000_000 - used
    )


if __name__ == "__main__":
    print(verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent))
