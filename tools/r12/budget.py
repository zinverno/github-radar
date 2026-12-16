"""Read-only preflight of a distinct R12 operation plan in integer micro-RUB."""

import sqlite3
from collections import Counter
from contextlib import closing
from hashlib import sha256

TOTAL = 1_000_000_000
VECTOR_TOTAL = 50_000_000
BLOCK = 150
QUOTA = 20
REVIEW = 200_595


def estimate(plan, ids, ledger):
    """Use flash_run.document_jobs rows keyed by decimal GitHub ID.

    The caller must compute rows from verified inputs, not accept client quotes.
    This report never authorizes payment or changes the R11.9 registration.
    """
    if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("invalid or duplicate GitHub IDs")
    if set(plan) != {str(i) for i in ids}:
        raise ValueError("include every project, including empty inputs")
    with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("select job, phase, held, cost, status from charges").fetchall()
    if not rows:
        raise ValueError("missing historical ledger")
    used = Counter()
    seen = {}
    for job, phase, held, cost, status in rows:
        if (
            type(held) is not int
            or held <= 0
            or (cost is not None and (type(cost) is not int or not 0 <= cost <= held))
            or job in seen
        ):
            raise ValueError("inconsistent historical settlement")
        used[phase] += held if cost is None else cost
        seen[job] = "settled" if status == "ok" and cost is not None else "blocked"
    unique = set()
    counts = Counter()
    unpaid = {"analysis": [], "embedding": []}
    maxima = Counter()
    for i, record in plan.items():
        jobs = record["jobs"]
        if not jobs:
            counts["empty"] += 1
            continue
        if set(jobs) != set(unpaid):
            raise ValueError("incomplete document plan")
        for op, item in jobs.items():
            job, price = item["job"], item["maximum"]
            if not job or job in unique or type(price) is not int or price <= 0:
                raise ValueError("duplicate or unpriced operation")
            unique.add(job)
            state = seen.get(job, "new")
            counts[f"{op}-{state}"] += 1
            if state == "new":
                unpaid[op].append(i)
                maxima[op] += price
    for group in unpaid.values():
        group.sort(key=lambda i: sha256(f"radar/r12/{i}".encode()).digest())
    flash = unpaid["analysis"]
    blocks = [flash[i : i + BLOCK] for i in range(0, len(flash), BLOCK)]
    checks = sum(len(b) * QUOTA // BLOCK for b in blocks)
    maxima["review"] = checks * REVIEW
    ceiling = maxima.total()
    total_left = TOTAL - used.total() - ceiling
    vectors_left = VECTOR_TOTAL - used["vectors"] - maxima["embedding"]
    return dict(
        costs=dict(maxima),
        counts=dict(counts),
        blocks=blocks,
        vectors=unpaid["embedding"],
        reviewLimit=checks,
        maximum=ceiling,
        spentAndHeld=used.total(),
        remaining=total_left,
        vectorsRemaining=vectors_left,
        withinLimits=min(total_left, vectors_left) >= 0,
    )


def preflight(policy, docs, ids):
    """Build quotes with the installed provider code, never fetch a price or a key."""
    from tools.r11 import flash_run, negative

    if negative.maximum() != REVIEW:
        raise ValueError("compact price changed")
    if set(docs) != set(ids) or any(i != d["id"] for i, d in docs.items()):
        raise ValueError("unexpected document membership")
    plan = {str(i): flash_run.document_jobs(policy, i, docs[i]) for i in ids}
    return plan, estimate(plan, ids, policy.path)
