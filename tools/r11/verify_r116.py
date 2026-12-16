"""Recalculate the de-identified R11.6 panel, coverage and spending offline."""

import hashlib
import json
import sys
from pathlib import Path

if __package__:
    from tools.r11.verify_r115 import check, metrics
else:
    from verify_r115 import check, metrics


def verify(folder):
    expected = {"R11_6.md", "verify_r115.py", "verify_r116.py", "evidence.json"}
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        check(name in expected, "manifest")
        check(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, "checksum")
        expected.remove(name)
    check(not expected, "incomplete evidence")
    e = json.loads((folder / "evidence.json").read_bytes())
    gate = e["quality"]
    check(
        hashlib.sha256(json.dumps(gate, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        == e["decision"],
        "gate",
    )
    rows = e["panel"]
    check(len(rows) == 64 and sum(x[-1] for x in rows) >= 30, "draw")
    known = [x for x in rows if x[0] != "unknown"]
    score = gate["score"]
    for k, j in (("first", 1), ("final", 2), ("previous", 2)):
        pairs = [(x[0], x[j]) for x in known if k != "previous" or x[-1]]
        actual = metrics(pairs)
        check(abs(actual.pop("macroF1") - score[k]["macroF1"]) < 1e-12, "macro F1")
        check(dict(actual, macroF1=score[k]["macroF1"]) == score[k], k)
    check(score["unclear"] == [x[2] for x in rows if x[0] == "unknown"], "unclear")
    check(score["fixes"] == sum(y == b != a for y, a, b, _ in known), "fixes")
    check(score["regressions"] == sum(y == a != b for y, a, b, _ in known), "regressions")
    c = gate["checks"]
    check(c["technical"] == all(n >= 0.98 * m for n, m in gate["technical"].values()), "technical")
    check(c["roles"] == (score["final"]["accuracy"] >= 0.90), "roles")
    check(c["resolved"] == (score["previous"]["accuracy"] >= 0.85), "previous")
    check(c["macro"] == (score["final"]["macroF1"] >= 0.80), "macro")
    check(gate["passed"] == all(c.values()), "admission")
    stats = e["statistics"]
    check(stats["a"]["n"] == stats["b"]["n"] == 3000, "members")
    for k in ("n", "vectors"):
        check(stats["a"][k] + stats["b"][k] - e["both"][k] == stats["all"][k], k)
    for group in stats.values():
        for part in ("author", "extended"):
            v = group[part]
            check(v["n"] == v["technical"] + v["failed"] + v["missing"], "coverage")
            check(v["technical"] == v["analyzed"] + v["disputed"], "disputes")
            check(
                v["analyzed"] == sum(v[k] for k in ("primary", "auxiliary", "other", "unknown")),
                "role",
            )
            check(
                v["fields"].get("role", 0) + v["automaticFields"].get("role", 0) == v["analyzed"],
                "origin",
            )
    costs = e["budget"]
    total = sum(sum(v) for v in costs.values())
    check(sum(costs["pilot"]) == gate["pilot"] <= 150_000_000 and total <= 1_000_000_000, "budget")
    check(all(0 <= cost <= bound for _, cost, bound in e["operations"]), "reservations")
    check(e["prior"] + sum(x[1] for x in e["operations"]) == total, "cumulative")
    queries = e["queries"]
    check(
        len(queries) == 20
        and all(len(bits) == 3 and set(bits) <= set("01") for _, *pair in queries for bits in pair),
        "queries",
    )
    return dict(
        revision=e["revision"],
        admitted=gate["passed"],
        committedMicroRUB=total,
        top3=[sum(row[k].count("1") for row in queries) for k in (1, 2)],
    )


if __name__ == "__main__":
    print(verify(Path(sys.argv[1])))
