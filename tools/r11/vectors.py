"""One private embedding pass. It never schedules a classification or pays for a retry."""

import os
import sqlite3
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from tools.r11 import registry, router
from tools.r11.acquire import Capture, now
from tools.r11.flash_run import DIM, remaining
from tools.r11.pricing import Policy, quote
from tools.r11.publish import key, withdrawals
from tools.r11.unseen import read

VISIBILITY = """query($ids:[ID!]!){nodes(ids:$ids){... on Repository{
 id databaseId isDisabled isFork visibility}}}"""


def visible(root, original, db, rows):
    """Check current identity without downloading the repository contents."""
    ids = [row["node"] for row in rows]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        client = Capture(Path(tmp), 0, 1)
        with client.client:
            data = client.request("/graphql", json={"query": VISIBILITY, "variables": {"ids": ids}})
    if any(e.get("type") != "NOT_FOUND" for e in data.get("errors", [])):
        raise ValueError("incomplete visibility check")
    denied = set(read(original, "public/revoked"))
    for row, item in zip(rows, data["data"]["nodes"], strict=True):
        if item and (item["id"], item["databaseId"]) != (row["node"], row["id"]):
            raise ValueError("identity changed")
        if not item or item["visibility"] != "PUBLIC" or item["isDisabled"] or item["isFork"]:
            denied.add(row["id"])
    with db:
        db.executemany("update project set hidden=1 where id=?", [(i,) for i in denied])
    return {r["id"] for r in rows} - withdrawals(root / "state/public", db)


def source(root, i, item, cfg):
    d = read(root, f"flash-docs/{i}")
    if (
        d["id"] != i
        or d["status"] not in ("author", "synthetic")
        or not d["lines"]
        or d["source"] != key([d["cleaner"], d["status"], d["lines"]])
        or d["source"] != item["source"]
        or d["commit"] != item["commit"]
        or registry.job_key(i, d, "embedding", cfg) != item["jobs"]["embedding"]["job"]
    ):
        raise ValueError("unbound embedding input")
    return d


def run(root, original, execute=None, *, tail=False, batched=False):
    p = Policy(root, revised=True)
    p.stage = "vectors"
    cfg = p.settings(DIM)
    plan = read(root, "flash-corpus")
    rows = {r["id"]: r for r in read(original, "union") + read(root, "rank/top")["rows"]}
    ids = [int(i) for i, row in plan.items() if "embedding" in row["jobs"]]
    jobs = {i: plan[str(i)]["jobs"]["embedding"] for i in ids}
    fingerprint = key([DIM, cfg["embedding"], jobs])
    p.refresh()
    path = root / "state/store.db"
    with (
        closing(sqlite3.connect(path, timeout=60)) as db,
        closing(sqlite3.connect(p.path)) as money,
    ):
        spent = dict(money.execute("select job,status from charges"))
        totals = Counter()
        todo = []
        for i in ids:
            job = jobs[i]
            d = source(root, i, plan[str(i)], cfg)
            if job["job"] in spent:
                if spent[job["job"]] == "pending":
                    totals["pending"] += 1
                elif spent[job["job"]] != "ok":
                    totals["held"] += 1
                elif registry.lookup(db, i, d, "embedding", cfg):
                    totals["cached"] += 1
                else:
                    registry.recover(db, money, i, d, "embedding", cfg)
                    totals["recovered"] += 1
                continue
            body = router.payload(cfg, d, "embedding")
            n, maximum = quote("embedding", body, p.count["embedding"], cfg["rates"]["embedding"])
            if (n, maximum) != (job["tokens"], job["maximum"]):
                raise ValueError("changed vector tariff")
            todo.append(i)
    estimation = remaining(p, {"corpus": [{"embedding": jobs[i]} for i in todo]})
    print(fingerprint, len(todo), estimation, dict(totals), flush=True)
    if execute is None:
        return
    if fingerprint != execute:
        raise ValueError("unapproved manifest")
    if tail:
        todo.reverse()
    p.approved = {jobs[i]["job"] for i in todo}

    if batched:
        from tools.r11.vector_batches import send

        def chunk(batch):
            with closing(sqlite3.connect(path, timeout=60)) as db:
                docs = [(i, source(root, i, plan[str(i)], cfg)) for i in batch]
                return send(p, cfg, db, docs)

        with closing(sqlite3.connect(path, timeout=60)) as db, ThreadPoolExecutor(4) as pool:
            for j in range(0, len(todo), 80):
                part = todo[j : j + 80]
                public = visible(root, original, db, [rows[i] for i in part])
                totals["withdrawn"] += len(part) - len(public)
                groups = []
                used = 0
                for i in part:
                    if i not in public:
                        continue
                    if not groups or len(groups[-1]) >= 12 or used + jobs[i]["tokens"] > 7900:
                        groups.append([])
                        used = 0
                    groups[-1].append(i)
                    used += jobs[i]["tokens"]
                totals["ready"] += sum(pool.map(chunk, groups))
                print(now(), dict(totals), flush=True)
        return

    def process(i):
        d = source(root, i, plan[str(i)], cfg)
        with closing(sqlite3.connect(path, timeout=60)) as db:
            if db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                return "withdrawn"
            try:
                value = router.perform(p.path, cfg, p.stage, i, d, "embedding")
            except RuntimeError as err:
                if "requires review" not in str(err) and "review previous" not in str(err):
                    raise
                return "held"
            registry.record(db, i, d, "embedding", cfg, value)
            return "ready"

    with closing(sqlite3.connect(path, timeout=60)) as db, ThreadPoolExecutor(10) as pool:
        for j in range(0, len(todo), 40):
            part = todo[j : j + 40]
            if tail:
                # Meet a concurrent forward pass without acquiring its jobs.
                with closing(sqlite3.connect(p.path, timeout=60)) as money:
                    if any(
                        money.execute(
                            "select 1 from charges where job=?", (jobs[i]["job"],)
                        ).fetchone()
                        for i in part
                    ):
                        break
            public = visible(root, original, db, [rows[i] for i in part])
            totals["withdrawn"] += len(part) - len(public)
            for result in pool.map(process, [i for i in part if i in public]):
                totals[result] += 1
            print(now(), dict(totals), flush=True)
            if totals["held"] > 4:
                raise RuntimeError("inspect unresolved receipts before continuing")


if __name__ == "__main__":
    import argparse

    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("original", type=Path)
    cli.add_argument("--execute")
    cli.add_argument("--tail", action="store_true")
    cli.add_argument("--batched", action="store_true")
    args = cli.parse_args()
    run(args.root, args.original, args.execute, tail=args.tail, batched=args.batched)
