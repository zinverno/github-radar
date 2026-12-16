"""Quote every eligible input without drawing, reading labels or calling a provider."""

import os
import sqlite3
import sys
from contextlib import closing
from multiprocessing import get_context
from pathlib import Path

from tools.r11 import review, unseen
from tools.r11.acquire import now, save
from tools.r11.plan import operations, read_doc
from tools.r11.pricing import Policy
from tools.r11.unseen import read


def ceilings(rows, count):
    # An upper bound over any panel, allowing even the most expensive mix of strata.
    # Maximize the joint cost per document, not each component independently.
    def total(row):
        return row["analysis"] + row["embedding"] + max(row["role"], row["card"])

    if len(rows) < count:
        raise ValueError("insufficient pool")
    top = sorted(rows, key=total, reverse=True)[:count]
    return dict(
        eligible=len(rows),
        count=count,
        analysis=sum(r["analysis"] for r in top),
        embedding=sum(r["embedding"] for r in top),
        review=sum(max(r["role"], r["card"]) for r in top),
        maximum=sum(map(total, top)),
    )


def prices(i):
    d = read_doc(root, i)
    raw = unseen.full(root, d)
    jobs = operations(i, d, cfg, policy.count)
    for k in ("role", "card"):
        q = review.question(d, raw, policy.count["analysis"], k)
        jobs[k] = review.estimate(i, q, cfg) if q["lines"] else dict(maximum=0)
    if any(v.get("job") in spent for v in jobs.values()):
        raise ValueError("attempted operation")
    return {k: v["maximum"] for k, v in jobs.items()}


if __name__ == "__main__":
    os.umask(0o077)
    root = Path(sys.argv[1])
    policy = Policy(root)
    cfg = policy.settings(read(root, "probe")["dimensions"])
    with closing(sqlite3.connect(f"file:{policy.path}?mode=ro", uri=True)) as db:
        spent = {j for (j,) in db.execute("select job from charges")}
        seen = {i for (i,) in db.execute("select distinct repo from usage")}
        with closing(sqlite3.connect(f"file:{root}/state/store.db?mode=ro", uri=True)) as index:
            seen.update(i for (i,) in index.execute("select id from project where hidden"))
    if not (root / "excluded-r113.json").exists():
        unseen.lock(root, "excluded-r113", dict(at=now(), ids=sorted(seen)))
    if not seen <= unseen.exclusions(root):
        raise ValueError("changed exclusions")
    # Private Linux host, verified tokenizers shared read-only by fork.
    with get_context("fork").Pool(3) as pool:
        values = list(
            pool.imap(
                prices,
                (r["id"] for r, _, _, _ in unseen.pool(root, unseen.exclusions(root))),
                chunksize=12,
            )
        )
    result = ceilings(values, 64)
    save(root / "control-bound.json", result)
    print(result)
