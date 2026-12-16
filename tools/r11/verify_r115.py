"""Verify the de-identified R11.5 archive offline. No records, credentials or model calls."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def check(ok, label):
    if not ok:
        raise ValueError(label)


def metrics(rows):
    classes = ("primary", "auxiliary", "other")
    counts = Counter(rows)
    matrix = {k: {v: counts[k, v] for v in (*classes, "unknown", "error")} for k in classes}
    correct = sum(counts[c, c] for c in classes)
    terms = []
    for c in classes:
        n = sum(matrix[c].values()) + sum(matrix[t][c] for t in classes)
        terms.append(2 * counts[c, c] / n if n else 0)
    return dict(
        correct=correct,
        n=len(rows),
        accuracy=correct / len(rows),
        matrix=matrix,
        macroF1=sum(terms) / 3,
        falseOther=counts["primary", "other"] + counts["auxiliary", "other"],
    )


def verify(folder):
    expected = {"R11_5.md", "verify_r115.py", "evidence.json"}
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        check(name in expected, "manifest")
        check(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, "checksum")
        expected.remove(name)
    check(not expected, "incomplete archive")
    e = json.loads((folder / "evidence.json").read_bytes())
    gate = e["quality"]
    panel = e["panel"]
    check(len(panel) == 64 and sum(p[-1] for p in panel) >= 30, "panel size")
    score = gate["score"]
    for k, j in (("first", 1), ("final", 2), ("previous", 2)):
        pairs = [(p[0], p[j]) for p in panel if k != "previous" or p[-1]]
        check(metrics(pairs) == score[k], "control " + k)
    check(sum(y == b != a for y, a, b, _ in panel) == score["fixes"], "corrections")
    check(sum(y == a != b for y, a, b, _ in panel) == score["regressions"], "regressions")
    c = gate["checks"]
    check(c["technical"] == all(n >= 0.98 * m for n, m in gate["technical"].values()), "technical")
    check(c["roles"] == (score["final"]["accuracy"] >= 0.90), "roles")
    check(c["resolved"] == (score["previous"]["accuracy"] >= 0.85), "unknown")
    check(c["macro"] == (score["final"]["macroF1"] >= 0.80), "macro")
    check(not gate["passed"] and not all(c.values()), "admission")
    stats = e["statistics"]
    check(stats["a"]["n"] == stats["b"]["n"] == 3000, "cohorts")
    for field in ("n", "vectors"):
        check(
            stats["a"][field] + stats["b"][field] - e["both"][field] == stats["all"][field], field
        )
    for group in stats.values():
        v = group["extended"]
        check(v["n"] == v["technical"] + v["failed"] + v["missing"], "partition")
        check(v["technical"] == v["analyzed"] + v["disputed"], "disputes")
        check(
            v["analyzed"] == sum(v[k] for k in ("primary", "auxiliary", "other", "unknown")),
            "role count",
        )
        check(v["fields"]["role"] == v["analyzed"], "reviewed fields")
    check(stats["all"]["vectors"] + sum(e["vectorFailures"].values()) == e["textCoverage"], "index")
    costs = e["budget"]
    total = sum(sum(v) for v in costs.values())
    check(
        sum(costs["pilot"]) == gate["pilot"] <= 150_000_000
        and sum(costs["vectors"]) <= 50_000_000
        and total <= 1_000_000_000,
        "budget",
    )
    return dict(revision=e["revision"], admitted=gate["passed"], committedMicroRUB=total)


if __name__ == "__main__":
    print(verify(Path(sys.argv[1])))
