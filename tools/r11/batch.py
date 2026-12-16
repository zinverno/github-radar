"""Closed worker entry point. Every network operation follows a reviewed manifest."""

import argparse
import json
import os
import sqlite3
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import Capture, now
from tools.r11.plan import manifest, read_doc
from tools.r11.pricing import Policy
from tools.r11.publish import key, revoked, withdrawals
from tools.r11.registry import job_key, lookup, record


def verify_visibility(root, original, identities, db):
    # A previous GitHub response must not authorize another transfer.
    with tempfile.TemporaryDirectory(dir=root) as fresh:
        result = Capture(Path(fresh), 0, 4).refresh(identities)
    denied = revoked(original / "public/revoked.json")
    denied.update(r["id"] for r in result if r.get("hidden"))
    with db:
        db.executemany("update project set hidden=1 where id=?", [(i,) for i in denied])
    denied.update(withdrawals(root / "state/public", db))
    return {r["id"] for r in result if r["id"] not in denied}


def execute(root, original, stage, sha, limit=None, only=None, quality=None):
    if stage == "initial" and (root / "flash-plan.json").exists():
        from tools.r11.flash_run import initial

        if limit is not None or only:
            raise ValueError("complete Flash manifest required")
        if (root / "r118-panel.json").exists():
            from tools.r11 import binary

            if original.resolve() != (root / "replacement").resolve() or sha != key(
                binary.remaining_plan(root)
            ):
                raise ValueError("changed binary manifest")
            return binary.initial(root, quality)
        if (root / "r117-panel.json").exists():
            from tools.r11 import extended

            if original.resolve() != (root / "replacement").resolve() or sha != key(
                extended.remaining_plan(root)
            ):
                raise ValueError("changed primary manifest")
            return extended.initial(root, quality)
        return initial(root, original, sha, quality)
    if stage == "initial":
        from tools.r11.quality import require

        gate = require(root, quality)
    elif stage not in ("pilot", "heldout", "fresh", "challenges"):
        raise ValueError("unknown stage")
    policy = Policy(root)
    plan = manifest(root, policy, stage)
    if sha != key(plan):
        raise ValueError("different plan")
    cfg = policy.settings(plan["dimensions"])
    ids = plan["documents"]
    old = {r["id"]: r for r in json.loads((root / "control.json").read_bytes())}
    rows = {r["id"]: r for r in json.loads((original / "union.json").read_bytes())}
    path = root / "state/store.db"
    policy.approved = {item["job"] for row in ids.values() for item in row["operations"].values()}
    if stage == "initial":
        policy.stage = "initial"
        cfg["decision"] = gate["decision"]
        with closing(sqlite3.connect(policy.path)) as money:
            spent = dict(money.execute("select job,coalesce(cost,held) from charges"))
        remaining = sum(
            item["maximum"]
            for row in ids.values()
            for item in row["operations"].values()
            if item["job"] not in spent
        )
        remaining += sum(
            max(
                (v["maximum"] for v in row.get("questions", {}).values() if v["job"] not in spent),
                default=0,
            )
            for row in ids.values()
            if not any(x["job"] in spent for x in row.get("questions", {}).values())
        )
        if remaining + sum(spent.values()) > router.amount(cfg["total_rub"]):
            raise RuntimeError("unfunded full run")
    policy.refresh()

    def process(i):
        d = read_doc(root, i)
        if (
            d["source"] != ids[i]["source"]
            or d["source"] != old[i]["input"]
            or d["commit"] != old[i]["commit"]
        ):
            raise ValueError("changed input")
        outcomes = []
        with closing(sqlite3.connect(path, timeout=30)) as db:
            db.execute("pragma foreign_keys=on")
            for op in [only] if only else ("analysis", "embedding"):
                if job_key(i, d, op, cfg) != ids[i]["operations"][op]["job"]:
                    raise ValueError("job mismatch")
                if lookup(db, i, d, op, cfg) or (
                    stage == "initial" and ids[i]["operations"][op]["job"] in spent
                ):
                    outcomes.append(op + "-cache")
                    continue
                if any(
                    i in revoked(base / "public/revoked.json")
                    for base in (original, root / "state")
                ) or db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                    raise ValueError("withdrawn")
                try:
                    value = router.perform(policy.path, cfg, policy.stage, i, d, op)
                except RuntimeError as err:
                    if "invalid" not in str(err) and "review previous" not in str(err):
                        raise
                    outcomes.append(op + ("-held" if "review previous" in str(err) else "-invalid"))
                    continue
                record(db, i, d, op, cfg, value)
                outcomes.append(op)
            if stage == "initial" and only != "embedding":
                from tools.r11.review import apply

                permitted = {v["job"] for v in ids[i].get("questions", {}).values()}
                entry = apply(db, root, d, cfg, permitted)
                outcomes.append("decision-" + (entry["status"] if entry else "missing"))
        return outcomes

    pending = [i for i in ids if ids[i]["operations"]][:limit]
    counts = Counter()
    with (
        closing(sqlite3.connect(path, timeout=30)) as db,
        ThreadPoolExecutor(max_workers=10) as pool,
    ):
        for j in range(0, len(pending), 10):
            part = pending[j : j + 10]
            visible = verify_visibility(root, original, [rows[i] for i in part], db)
            counts["withdrawn"] += len(part) - len(visible)
            for results in pool.map(process, [i for i in part if i in visible]):
                counts.update(results)
            print(now(), dict(counts), policy.usage(), flush=True)
            if counts["analysis-invalid"] > max(5, counts["analysis"]):
                raise ValueError("review grounding before continuing")


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("original", type=Path)
    cli.add_argument("stage", choices=["pilot", "heldout", "fresh", "challenges", "initial"])
    cli.add_argument("--quality")
    cli.add_argument("--execute", required=True)
    cli.add_argument("--limit", type=int)
    cli.add_argument("--only", choices=["analysis", "embedding"])
    args = cli.parse_args()
    execute(args.root, args.original, args.stage, args.execute, args.limit, args.only, args.quality)
