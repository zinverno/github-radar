"""Reproduce the de-identified primary-only control, coverage and budget offline."""

import hashlib
import json
import sys
from pathlib import Path

if __package__:
    from tools.r11.verify_r115 import check, metrics
else:
    from verify_r115 import check, metrics


def verify(folder):
    expected = {"R11_7.md", "verify_r115.py", "verify_r117.py", "evidence.json"}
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
    check(
        e["decision"] == "0eba6ecf2930f271ddf1828b05e241eaad60a4a568aaf8ea6145d83fc4979c49"
        and e["registration"] == "7513eb6bda4f5abb39403dcac97c48d727ce3b5639e9be5c34991e343e4d7c0e",
        "registered study",
    )
    panel = e["panel"]
    check(len(panel) == 150 and sum(r[3] for r in panel) == 26, "draw")
    check(gate["decision"] == "primary-only-1" and e["model"] == "flash-readme-6", "protocol")
    check(gate["score"]["fixes"] == gate["score"]["regressions"] == 0, "primary only")
    for group, subset in (
        ("final", panel),
        ("previous", [r for r in panel if r[2]]),
        ("partial", [r for r in panel if r[3]]),
        ("full", [r for r in panel if not r[3]]),
    ):
        score = metrics([(a, b) for a, b, _, _ in subset if a != "unknown"])
        target = gate["score"][group] if group in gate["score"] else e[group]
        check(score == target, group)
    scores = gate["score"]
    check(scores["first"] == scores["final"], "changed response")
    check(scores["unclear"] == [r[1] for r in panel if r[0] == "unknown"], "unclear cases")
    check(gate["technical"]["control"] == [sum(r[1] != "error" for r in panel), 150], "errors")
    checks = gate["checks"]
    check(
        checks["technical"] == all(n >= 0.98 * m for n, m in gate["technical"].values()), "validity"
    )
    check(checks["roles"] == (scores["final"]["accuracy"] > 0.90), "roles")
    check(checks["resolved"] == (scores["previous"]["accuracy"] >= 0.85), "previous")
    check(checks["macro"] == (scores["final"]["macroF1"] >= 0.80), "macro")
    check(gate["passed"] == all(checks.values()), "admission")
    stats = e["statistics"]
    check(stats["a"]["n"] == stats["b"]["n"] == 3000, "members")
    for k in ("n", "vectors"):
        check(stats["a"][k] + stats["b"][k] - e["both"][k] == stats["all"][k], k)
    for group in stats.values():
        for k in ("author", "extended"):
            v = group[k]
            check(v["n"] == v["technical"] + v["failed"] + v["missing"], "coverage")
            check(v["technical"] == v["analyzed"] + v["disputed"], "disputes")
            check(
                v["analyzed"] == sum(v[x] for x in ("primary", "auxiliary", "other", "unknown")),
                "roles",
            )
            check(
                v["analyzed"] == v["fields"].get("role", 0) + v["automaticFields"].get("role", 0),
                "origins",
            )
    check(
        e["revision"] == "5a6a32cf1231327d82bd24b5d906ca93283ce80657edd9938a0afcc27cec197b"
        and e["retainedCards"] == 225
        and e["embeddings"] == "2a9a3cc0b325da2aaee5239758872ed136f293c51b54ee7e66646b63603863cc",
        "catalog and retained artifacts",
    )
    check(e["browserCases"] == 88, "browser coverage")
    all_rows = stats["all"]
    check(all_rows["extended"]["n"] == e["textCoverage"] == 5766, "local search")
    check(all_rows["vectors"] == 5755 and e["passages"] == 486334, "retained indexes")
    audit = e["audit"]["control"]
    check(audit["inspected"] == audit["rejected"] + audit["visible"], "review count")
    check(audit["inspected"] + audit["masked"] == audit["total"], "field count")
    worker = e["worker"]
    check(
        worker["replayed"]
        and worker["recordedPool"]
        and not worker["published"]
        and not worker["paid"]
        and not worker["withdrawn"]
        and worker["state"] == "preview",
        "offline worker",
    )
    budget = e["budget"]
    total = sum(sum(v) for v in budget.values())
    check(sum(budget["pilot"]) == gate["pilot"] <= 150_000_000 and total <= 1_000_000_000, "limits")
    check(sum(budget["vectors"]) == 8_259_927, "vectors")
    check(sum(v[1] for v in budget.values()) == 1_098_367, "holds")
    check(0 < gate["pilot"] - 114_726_364 <= 14_003_543, "pilot")
    check(gate["passed"] or total == gate["pilot"] + 8_259_927, "blocked initial")
    return dict(
        revision=e["revision"],
        admitted=gate["passed"],
        committedMicroRUB=total,
        correct=scores["final"]["correct"],
        total=scores["final"]["n"],
    )


if __name__ == "__main__":
    print(verify(Path(sys.argv[1])))
