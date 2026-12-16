"""Recompute the anonymized R11.9 comparison and admission with Python's stdlib."""

import hashlib
import json
import sys
from pathlib import Path

if __package__:
    from tools.r11.binary_metrics import breakdown, criteria, metrics
else:
    from binary_metrics import breakdown, criteria, metrics


def check(value, label):
    if not value:
        raise ValueError(label)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def old(rows, report):
    check(len(rows) == 150 and metrics((x[0], x[1]) for x in rows) == report["metrics"], "primary")
    for col, name in [(3, "text"), (4, "qwen")]:
        selected = [x for x in rows if x[col]]
        check(len(selected) <= 20 and all(x[1] == "other" for x in selected), "eligibility")
        misses = [x for x in selected if x[0] in ("primary", "auxiliary")]
        check(
            report[name]
            == dict(
                selected=len(selected),
                misses=len(misses),
                partial=sum(x[2] for x in misses),
                cited=sum(x[5] for x in misses),
                correctAtRisk=len(selected) - len(misses),
            ),
            "retrieval",
        )


def trial(control, quota):
    from collections import Counter

    gate, rows = control["gate"], control["rows"]
    check(len(rows) == 150, "size")
    check(
        all(
            first == last or (first, last, status) == ("other", "ai", "ok")
            for _, first, last, _, _, _, status in rows
        ),
        "change",
    )
    checks = Counter(x[-1] for x in rows)
    check(
        checks == gate["reviews"] and 150 - checks["not-selected"] == gate["reviewed"] <= quota,
        "reviews",
    )
    check(all(x[1] == "other" or x[-1] == "not-selected" for x in rows), "reviewed positive")
    for col, name in [(1, "firstBinary"), (2, "binary")]:
        records = [[r[0], "primary" if r[col] == "ai" else r[col], r[3], r[4]] for r in rows]
        result = breakdown(records)
        for size in ("short", "medium", "long"):
            result[size] = metrics(
                (v[0], v[1]) for v, x in zip(records, rows, strict=True) if x[5] == size
            )
        check(result == gate[name], "metrics")
    fixed = sum(x[0] in ("primary", "auxiliary") and x[2] == "ai" for x in rows)
    lost = sum(x[0] == "other" and x[2] == "ai" for x in rows)
    check((fixed, lost) == (gate["fixed"], gate["regressed"]), "changes")
    check(gate["technical"]["control"] == [sum(x[1] != "error" for x in rows), 150], "technical")
    flags = gate["checks"]
    check(
        flags["technical"] == all(n * 100 >= 98 * m for n, m in gate["technical"].values()),
        "validity",
    )
    check(all(flags[k] == v for k, v in criteria(gate["binary"]).items()), "thresholds")
    check(gate["passed"] == all(flags.values()), "admission")
    return "PASS" if gate["passed"] else "NO_GO"


def verify(folder):
    files = {"verify_r119.py", "binary_metrics.py", "R11_9.md", "evidence.json"}
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        check(
            name in files and hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha,
            "digest",
        )
        files.remove(name)
    check(not files, "incomplete")
    e = json.loads((folder / "evidence.json").read_bytes())
    check(
        digest(e) == "3084dc703d02dd5a613a46dead31cc9051f32b4fc678b1e8a510d760ca7f85dc", "evidence"
    )
    check(
        e["registration"] == "8bc307b46115113912cc731a2453bc3a0f4ad7d206352fd6799c19fb6e07950b",
        "registration",
    )
    check(
        e["priorGate"] == "310855525363bb4cf04148a0b0d4a07a01e3ca11651b5f3aba2a9fbabb17df75",
        "previous",
    )
    check(
        e["embeddings"] == "2a9a3cc0b325da2aaee5239758872ed136f293c51b54ee7e66646b63603863cc",
        "vectors",
    )
    for version in ("r117", "r118"):
        old(e["previous"][version], e["discovery"][version])
    quote = e["budget"]
    check(quote["quota"] == 20 and quote["proInitial"] == 33 * 20 + 141 * 20 // 150, "quota")
    check(quote["pilot"] == 14296397 + 20 * 200595 <= 150000000 - quote["used"]["pilot"], "pilot")
    check(
        quote["project"] == 491829277 + 698 * 200595 <= 1000000000 - quote["used"]["total"], "all"
    )
    pilot = sum(c + h for phase, _, c, h in e["charges"] if phase == "pilot")
    total = sum(c + h for _, _, c, h in e["charges"])
    check(pilot <= quote["pilot"] and total <= quote["project"], "spend")
    check(sum(e["ledger"].values()) == total + quote["used"]["total"], "accounting")
    decision = trial(e["control"], 20) if e["control"] else "NOT_RUN"
    if decision != "PASS":
        check(all(x[0] == "pilot" for x in e["charges"]), "premature bulk")
    if decision == "NOT_RUN":
        check(not e["charges"] and e["rules"] == "r11.8", "unmeasured")
    else:
        gate = e["control"]["gate"]
        check(gate["registration"] == e["registration"], "wrong trial")
        check(
            digest(gate) == "eefb25b404f88870c8fc615481778d32703ca489df65b9ffcaf34a032a72a103",
            "gate",
        )
        check(gate["pilot"] == pilot + quote["used"]["pilot"], "pilot settlement")
        check(e["rules"] == "r11.9", "wrong projection")
        check(set(e["operations"]) == {row[0] for row in e["charges"]}, "missing settlement")
        for phase, count, paid, held in e["charges"]:
            op = e["operations"][phase]
            check(count == op["flash"] + op["pro"], "operations")
            check(paid == op["flashPaid"] + op["proPaid"], "price")
            check(held == op["flashHeld"] + op["proHeld"], "reserves")
            check(op["flash"] == (150 if phase == "pilot" else 5091), "primary count")
            check(op["pro"] <= (20 if phase == "pilot" else 678), "review quota")
            check(op["proHeld"] + op["proPaid"] <= op["pro"] * 200595, "compact price")
            check(0 <= op["aiOnly"] <= op["proOK"] <= op["pro"], "compact coverage")
        panel = e["operations"]["pilot"]
        check(
            panel["pro"] == gate["reviewed"] and panel["proOK"] == gate["reviews"]["ok"],
            "review count",
        )
        check(
            panel["veto"] == gate["binary"]["all"]["covered"] - gate["binary"]["all"]["correct"],
            "disputes",
        )
    a, b, both, all_ids = (e["statistics"][g] for g in ("a", "b", "both", "all"))
    withdrawn = sum(r.get("withdrawn", 0) for r in e["operations"].values())
    check(
        [x["n"] for x in (a, b, both, all_ids)] == [3000, 3000, 214 + withdrawn, 5786 - withdrawn],
        "membership",
    )
    if decision == "PASS":
        check(set(e["operations"]) == {"pilot", "initial"}, "incomplete manifest")
        rows = list(e["operations"].values())
        check(withdrawn == 1 and e["operations"]["initial"]["withdrawnOK"] == 1, "withdrawals")
        check(
            all_ids["extended"]["technical"]
            == 524 + sum(r["flashOK"] - r.get("withdrawnOK", 0) for r in rows),
            "coverage",
        )
        check(all_ids["extended"]["aiOnly"] == sum(r["aiOnly"] for r in rows), "corrections")
        check(all_ids["binary"]["pending"] == 0, "queue")
    buckets = ("ai", "nonAI", "disputed", "unknown", "pending", "failed", "unavailable")
    for k in buckets:
        check(a["binary"][k] + b["binary"][k] - both["binary"][k] == all_ids["binary"][k], "union")
    for sample in e["statistics"].values():
        for group in (sample, sample["author"], sample["extended"]):
            v = group["binary"]
            check(sum(v[k] for k in buckets) == group["n"], "partition")
            n = v["ai"] + v["nonAI"]
            check(n == v["decided"] and v["share"] == (v["ai"] / n if n else None), "share")
            if group is not sample:
                check(group["technical"] == n + v["unknown"] + v["disputed"], "coverage")
                check(
                    v["ai"] == group["primary"] + group["auxiliary"] + group.get("aiOnly", 0),
                    "roles",
                )
    return dict(
        decision=decision,
        additionalMicroRUB=total,
        technical=all_ids["extended"]["technical"],
        analyzed=all_ids["binary"]["decided"],
        revision=e["revision"],
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")), indent=2))
