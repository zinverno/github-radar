"""R11.8 scoring, shared by the private gate and the offline verification bundle."""

from collections import Counter
from math import sqrt

LABELS = {"primary": "ai", "auxiliary": "ai", "other": "non-ai", "unknown": "unknown"}
CLASSES = ("ai", "non-ai")


def interval(n, total):
    """Two-sided 95% Wilson score interval for a proportion, no continuity correction."""
    if not total:
        return None
    z = 1.959963984540054
    p = n / total
    center = p + z**2 / (2 * total)
    half = z * sqrt(p * (1 - p) / total + z**2 / (4 * total**2))
    return [
        max(0, (center - half) / (1 + z**2 / total)),
        min(1, (center + half) / (1 + z**2 / total)),
    ]


def metrics(pairs):
    matrix = {c: dict.fromkeys((*CLASSES, "unknown", "error"), 0) for c in CLASSES}
    unclear = Counter()
    for truth, answer in pairs:
        actual = LABELS[truth]
        prediction = "error" if answer == "error" else LABELS[answer]
        if actual == "unknown":
            unclear[prediction] += 1
        else:
            matrix[actual][prediction] += 1
    classes = {}
    for c in CLASSES:
        support = sum(matrix[c].values())
        predicted = sum(row[c] for row in matrix.values())
        tp = matrix[c][c]
        classes[c] = dict(
            n=support,
            predicted=predicted,
            tp=tp,
            precision=tp / predicted if predicted else None,
            recall=tp / support if support else None,
            precision95=interval(tp, predicted),
            recall95=interval(tp, support),
            f1=2 * tp / (support + predicted) if support + predicted else 0,
        )
    n = sum(row["n"] for row in classes.values())
    correct = sum(row["tp"] for row in classes.values())
    covered = sum(row["predicted"] for row in classes.values())
    return dict(
        matrix=matrix,
        classes=classes,
        unclear=dict(unclear),
        correct=correct,
        n=n,
        accuracy=correct / n if n else None,
        accuracy95=interval(correct, n),
        covered=covered,
        coverage=covered / n if n else None,
        macroF1=sum(row["f1"] for row in classes.values()) / 2,
    )


def breakdown(rows):
    return {
        name: metrics((a, b) for a, b, old, partial in rows if match(old, partial))
        for name, match in (
            ("all", lambda o, p: True),
            ("previous", lambda o, p: o),
            ("full", lambda o, p: not p),
            ("partial", lambda o, p: p),
        )
    }


def criteria(report):
    result, old = report["all"], report["previous"]
    return dict(
        accuracy=10 * result["correct"] > 9 * result["n"],
        macro=result["macroF1"] >= 0.80,
        resolved=bool(old["n"] and 100 * old["correct"] >= 85 * old["n"]),
    )


def status(role, analysis_status):
    if analysis_status in ("invalid", "http-error", "rate-limit", "uncertain"):
        return "failed"
    return LABELS.get(role, role)


def aggregate(rows):
    counts = Counter(r["classification"] for r in rows)
    decided = counts["ai"] + counts["non-ai"]
    by_origin = {}
    for origin in ("checked", "automatic"):
        by_origin[origin] = dict(Counter(r["role"] for r in rows if r.get("roleOrigin") == origin))
    tech = Counter(name for r in rows for name in set(t.casefold() for t in r["technologies"]))
    return dict(
        ai=counts["ai"],
        nonAI=counts["non-ai"],
        unknown=counts["unknown"],
        pending=counts["pending"],
        disputed=counts["disputed"],
        failed=counts["failed"],
        unavailable=counts["unavailable"],
        decided=decided,
        share=counts["ai"] / decided if decided else None,
        origins=by_origin,
        technologies=sorted(tech.items(), key=lambda x: (-x[1], x[0]))[:15],
        comparison=dict(
            tags=sum(r["tagAI"] for r in rows if r["classification"] in CLASSES),
            gained=sum(not r["tagAI"] and r["classification"] == "ai" for r in rows),
            lost=sum(r["tagAI"] and r["classification"] == "non-ai" for r in rows),
        ),
    )
