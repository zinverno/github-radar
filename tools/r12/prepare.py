"""Build the private expansion candidate and quote integer micro-RUB without dispatch."""

import argparse
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.r11 import cohorts, flash_run, registry, review, study
from tools.r11.acquire import digest, save
from tools.r11.pricing import Policy
from tools.r11.publish import key, withdrawals
from tools.r11.unseen import read
from tools.r12 import budget, documents, expand


def membership(folder):
    receipt = read(folder, "membership")
    if (
        receipt["base"] != expand.BASE
        or receipt["size"] != expand.SIZE
        or set(receipt["sha256"])
        != {"capture.json", "a/top.json", "b/reserve.json", *expand.OUTPUTS}
        or any(digest((folder / k).read_bytes()) != v for k, v in receipt["sha256"].items())
    ):
        raise ValueError("unverified R12 membership")
    selection = read(folder, "selection")
    ids = expand.identity(read(folder, "union"))
    a, b = map(set, (selection["a"], selection["b"]))
    if (
        len(a) != expand.SIZE
        or len(b) != expand.SIZE
        or a | b != ids.keys()
        or ids.keys() & set(read(folder, "hidden"))
        or len(ids) != 2 * expand.SIZE - len(a & b)
    ):
        raise ValueError("inconsistent memberships")
    return receipt, ids


def stage(root, folder):
    _, rows = membership(folder)
    rank = read(folder, "a/top")
    denied = read(folder, "hidden")
    with closing(cohorts.connect(root / "state/store.db")) as db:
        with db:
            cohorts.observe(db, rows.values())
            db.executemany("insert or ignore into project values(?,1)", [(i,) for i in denied])
            db.executemany("update project set hidden=1 where id=?", [(i,) for i in denied])
        if withdrawals(root / "state/public", db) & rows.keys():
            raise ValueError("withdrawal before processing")
    for path in ("rank", "replacement/public", "new", "flash-docs"):
        (root / path).mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, value in (
        ("rank/top", rank),
        ("replacement/union", list(rows.values())),
        ("replacement/public/revoked", denied),
    ):
        expand.write_once(root / (name + ".json"), value)
    documents.fetch(root, list(rows.values()))
    totals = documents.prepare(root, list(rows.values()))
    print("prepared", totals, flush=True)
    save(root / "sources.json", totals)


class Inputs:
    """Lazy integer-keyed mapping. Avoid materializing all multilingual inputs on 8 GB."""

    def __init__(self, root, rows):
        self.root, self.rows = root, rows

    def __iter__(self):
        return iter(self.rows)

    def __getitem__(self, i):
        doc = study.source(self.root, i)
        if doc["commit"] != self.rows[i]["commit"]:
            raise ValueError("mismatched pin")
        if doc["lines"] and key(doc["analysis_lines"]) != doc["analysis_hash"]:
            raise ValueError("mismatched analysis")
        return doc

    def items(self):
        return ((i, self[i]) for i in self)


def verify_cache(root, policy, docs, plan):
    cfg = policy.settings(flash_run.DIM)
    counts = Counter()
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path.as_uri() + "?mode=ro", uri=True)) as money,
    ):
        for i, d in docs.items():
            if d["lines"]:
                study.full(root, d)
            for op, item in plan[str(i)]["jobs"].items():
                job = item["job"]
                charge = money.execute(
                    "select status,cost from charges where job=?", (job,)
                ).fetchone()
                saved = registry.primary(db, i, d, op, cfg)
                if charge and charge[0] == "ok" and charge[1] is not None:
                    if not saved:
                        registry.recover(db, money, i, d, op, cfg)
                        saved = registry.primary(db, i, d, op, cfg)
                    paid = review.receipt(money, job)[1]
                    for _ in range(2):
                        paid = registry.checked_value(d, op, paid, cfg["dimensions"], cfg)
                    if (
                        not saved
                        or paid != saved[0]
                        or money.execute(
                            "select repo,operation,model from usage where job=?", (job,)
                        ).fetchone()
                        != (i, op, cfg[op])
                    ):
                        raise ValueError("unverified cache entry")
                    counts[op] += 1
                elif saved:
                    raise ValueError("unsettled artifact")
                elif charge:
                    counts[op + "-blocked"] += 1
    return dict(counts)


def preflight(root, folder):
    receipt, rows = membership(folder)
    policy = Policy(root, revised=True)
    docs = Inputs(root, rows)
    plan, estimate = budget.preflight(policy, docs, sorted(rows))
    print(
        "quote", {k: v for k, v in estimate.items() if k not in ("blocks", "vectors")}, flush=True
    )
    save(root / "prepared-plan.json", plan)
    validated = verify_cache(root, policy, docs, plan)
    print("verified reusable", validated, flush=True)
    expand.write_once(root / "current-corpus.json", plan)
    expand.write_once(
        root / "quote.json",
        dict(estimate=estimate, validated=validated, membership=key(receipt), plan=key(plan)),
    )


def run():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("stage", "quote"))
    cli.add_argument("root", type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    (stage if args.step == "stage" else preflight)(args.root / "data", args.root / "capture")


if __name__ == "__main__":
    run()
