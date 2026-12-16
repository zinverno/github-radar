"""Portable offline check of the R11.2 review archive. Standard library only."""

import hashlib
import json
from collections import Counter
from pathlib import Path

CLASSES = ("primary", "auxiliary", "other")


def score(cases, field="after"):
    rows = [r for r in cases if r["truth"] in CLASSES]
    correct = sum(r["truth"] == r[field] for r in rows)
    f = []
    for label in CLASSES:
        tp = sum(r["truth"] == r[field] == label for r in rows)
        n = sum((r["truth"] == label) + (r[field] == label) for r in rows)
        f.append(2 * tp / n if n else 0)
    return len(rows), correct, sum(f) / 3


def verify(root):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    for line in (root / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        p = root / name
        if (
            not p.resolve().is_relative_to(root.resolve())
            or hashlib.sha256(p.read_bytes()).hexdigest() != sha
        ):
            raise ValueError("archive checksum mismatch")
    summary = read("quality")
    cases = read("unseen-score")
    assert len(cases) == 64 and [r["index"] for r in cases] == list(range(len(cases)))
    for field in ("before", "after"):
        n, c, f = score(cases, field)
        expected = summary["role" if field == "after" else "before"]
        assert (n, c, f) == (expected["n"], expected["correct"], expected["macroF1"])
    u = [r for r in cases if r["old"] == "unknown"]
    un, uc, _ = score(u)
    assert un >= 30 and uc == summary["previousUnknown"]["correct"]
    assert score(read("fresh-score"), "before")[:2] == (61, 51)
    assert score(read("heldout-score"), "before")[:2] == (62, 51)
    determinate = [r for r in cases if r["truth"] in CLASSES]
    fixes = sum(r["truth"] == r["after"] != r["before"] for r in determinate)
    regressions = sum(r["truth"] == r["before"] != r["after"] for r in determinate)
    assert (fixes, regressions) == (8, 10)
    payments = read("money")
    total = payments["charged"] + sum(x["amount"] for x in payments["held"])
    assert len(payments["held"]) == 13 and total == summary["costUpper"] == payments["total"]
    assert total == 36_282_217 + sum(v["activity"]["paid"] for v in payments["groups"].values())
    assert payments["pilotRemaining"] + total == 50_000_000
    for v in payments["groups"].values():
        assert v["activity"]["paid"] <= v["reserved"]["ceiling"]
    audit = read("citations")
    assert len(audit) == sum(summary[k]["pairs"] for k in ("pilot", "heldout", "challenges"))
    assert all(r["note"] and len(r["proof"]["decision"]) == 64 for r in audit)
    position = summary["position"]["cases"]
    assert len(position) == 40
    for p in position:
        expected = {5: ["mention", "absent"], 6: ["comparison", "comparison"]}
        assert p["valid"] == (p["tools"] == expected.get(p["case"], ["absent", "absent"]))
    retrieval = summary["retrieval"]
    dense = retrieval["dense"]

    def pairs(k):
        return summary[k]["pairs"] >= 0.98 * summary[k]["eligible"]

    checks = dict(
        budget=0 < total <= 50_000_000,
        roles=c / n >= 0.9,
        macro=f >= 0.8,
        resolved=uc / un >= 0.85,
        pilotPairs=pairs("pilot"),
        controlPairs=pairs("heldout"),
        pairs=pairs("pilot") and pairs("heldout"),
        grounding=all(not r["rejections"] for r in audit),
        tools=all(r["valid"] for r in position),
        positions=all(r["correct"] for r in position),
        retrieval=dense["ndcg"] >= max(retrieval[k]["ndcg"] for k in ("tags", "sparse"))
        and dense["comparable"] + dense["noMatch"] >= 30,
    )
    assert summary["checks"] == checks and summary["passed"] == all(checks.values())
    api = read("api")
    for name in ("coverage", "radar", "reranked"):
        rows = read(name)
        assert len(rows) == len({r["item"] for r in rows})
        a, b = ({r["item"] for r in rows if r[k]} for k in ("a", "b"))
        assert api[name]["size"] == dict(all=len(a | b), a=len(a), b=len(b), both=len(a & b))
        assert api[name]["gateBlocked"] and api[name]["vectors"] == sum(r["vector"] for r in rows)
        assert api[name]["cards"] == Counter(r["analysisStatus"] for r in rows)["ok"]
        if name == "coverage":
            radar = {r["item"]: r["b"] for r in rows if r["b"]}
        else:
            assert radar == {r["item"]: r["b"] for r in rows if r["b"]}
    assert len(a) == len(b) == 3000 and len(a | b) == 5787
    worker = read("worker")
    assert worker["replayed"] and worker["state"] == "queued" and not worker["paid"]
    assert worker["pending"] == sum(
        n for _, state, n in worker["operations"] if state in ("waiting", "failed")
    )
    print(
        f"Verified {c}/{n}, {fixes} fixes, {regressions} regressions, "
        f"{total} micro-RUB. Admission {summary['passed']}."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    verify(Path(__file__).parent)
