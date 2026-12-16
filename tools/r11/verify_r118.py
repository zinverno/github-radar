"""Reproduce the binary decision and publication totals offline, without private inputs."""

import hashlib
import json
import sys
from pathlib import Path

if __package__:
    from tools.r11.binary_metrics import breakdown, criteria, metrics
    from tools.r11.verify_r115 import check
    from tools.r11.verify_r115 import metrics as three
else:
    from binary_metrics import breakdown, criteria, metrics
    from verify_r115 import check
    from verify_r115 import metrics as three


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def inspect_groups(groups):
    a, b, both, union = [groups[k] for k in ("a", "b", "both", "all")]
    check(a["n"] == b["n"] == 3000 and both["n"] == 214, "membership")
    for k in ("n", "vectors"):
        check(a[k] + b[k] - both[k] == union[k], k)
    buckets = ("ai", "nonAI", "unknown", "failed", "pending", "unavailable", "disputed")
    for k in buckets:
        check(a["binary"][k] + b["binary"][k] - both["binary"][k] == union["binary"][k], k)
    for group in groups.values():
        for sample in (group, group["author"], group["extended"]):
            v = sample["binary"]
            check(sum(v[k] for k in buckets) == sample["n"], "partition")
            check(v["decided"] == v["ai"] + v["nonAI"], "denominator")
            check(v["share"] == (v["ai"] / v["decided"] if v["decided"] else None), "share")
            if sample is group:
                continue
            check(
                sample["technical"] + sample["failed"] + sample["missing"] == sample["n"],
                "coverage",
            )
            check(sample["technical"] == v["decided"] + v["disputed"] + v["unknown"], "technical")
            check(v["ai"] == sample["primary"] + sample["auxiliary"], "AI roles")
            check(v["nonAI"] == sample["other"], "Non-AI")
            for role in ("primary", "auxiliary", "other", "unknown"):
                check(sum(o.get(role, 0) for o in v["origins"].values()) == sample[role], "origin")
    check([union["binary"][k] for k in buckets] == [242, 192, 3, 1, 5241, 20, 87], "visible claims")


def verify(folder):
    names = {"R11_8.md", "binary_metrics.py", "verify_r115.py", "verify_r118.py", "evidence.json"}
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        check(name in names, "manifest")
        check(hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha, "checksum")
        names.remove(name)
    check(not names, "missing file")
    e = json.loads((folder / "evidence.json").read_bytes())
    gate = e["quality"]
    check(
        digest(gate) == "310855525363bb4cf04148a0b0d4a07a01e3ca11651b5f3aba2a9fbabb17df75", "gate"
    )
    check(
        e["registration"] == "b26ba50530831253e11f2544543b872d19a7b29d832d6b342ead69e7353f1a73",
        "registration",
    )
    check(
        digest(e["panel"]) == "7278c8c1437685c2278cdf63eae806bee4653502208b0d3ffc649ffa627ee961",
        "panel",
    )
    check(
        digest(e["previous"]) == "a6fd9e6399f1ac1d283e8bf91ddbe0dac73219990f0b5bbf33f8d29248c85129",
        "archives",
    )
    rows = [r[:4] for r in e["panel"]]
    score = breakdown(rows)
    check(len(rows) == 150 and score == gate["binary"], "binary metrics")
    check(
        three([(a, b) for a, b, _, _ in rows]) == gate["score"]["first"] == gate["score"]["final"],
        "roles",
    )
    checks = gate["checks"]
    check(all(checks[k] == v for k, v in criteria(score).items()), "thresholds")
    check(
        checks["technical"] == all(100 * n >= 98 * m for n, m in gate["technical"].values()),
        "validity",
    )
    check(gate["passed"] == all(checks.values()) and not gate["passed"], "admission")
    check(
        e["revision"] == "4e8780abed36a4bbdab65b337e80a4022d20079ab99c092f8e185b58ff9a3c27",
        "preview",
    )
    check(
        e["embeddings"] == "2a9a3cc0b325da2aaee5239758872ed136f293c51b54ee7e66646b63603863cc",
        "vectors",
    )
    inspect_groups(e["statistics"])
    check(
        e["passages"] == 486334
        and e["textCoverage"] == 5766
        and e["statistics"]["all"]["vectors"] == 5755,
        "index",
    )
    check(e["budget"] == {"pilot": [130644937, 1031119], "vectors": [8192679, 67248]}, "budget")
    total = sum(map(sum, e["budget"].values()))
    check(
        total <= 1_000_000_000 and sum(e["budget"]["pilot"]) == gate["pilot"] <= 150_000_000,
        "limits",
    )
    check(
        e["worker"]["paid"] == 0 and not e["worker"]["published"] and e["worker"]["replayed"],
        "worker",
    )
    history = {k: metrics(v) for k, v in e["previous"].items()}
    check(history["117-first"]["correct"] == 139, "R11.7")
    by_length = {
        k: metrics((r[0], r[1]) for r in e["panel"] if r[4] == k)
        for k in sorted({r[4] for r in e["panel"]})
    }
    return dict(
        passed=gate["passed"],
        score=score,
        by_length=by_length,
        history=history,
        total_micro_rub=total,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent), indent=2
        )
    )
