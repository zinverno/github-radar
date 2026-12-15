"""One bounded second reading of ambiguous or explicitly invalid (settled) jobs."""

import argparse
import json
import os
import re
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import now, save
from tools.r11.batch import verify_visibility
from tools.r11.plan import binding, operations, read_doc
from tools.r11.pricing import Policy
from tools.r11.publish import key, revoked
from tools.r11.reading import outline, select
from tools.r11.registry import job_key, primary, record, review_key


def additional(root, d, count):
    i = d["id"]
    path = root / f"repairs/{i}.json"
    if not path.exists():
        path = root / f"pinned/{i}.json"
    raw = json.loads(path.read_bytes())
    if d["status"] == "synthetic":
        if raw["lines"] != d["lines"] or d["commit"] != raw["commit"]:
            raise ValueError("changed synthetic source")
        return dict(d, review=True)
    if raw["source_hash"] != d["source_hash"] or d["commit"] != raw["commit"]:
        raise ValueError("changed review source")
    _, candidates = outline(raw["lines"])
    main = select(candidates, count, budget=1150)
    extra = select(candidates, count, budget=950, exclude=d["lines"])
    if not extra:
        main = d["lines"]
    lines = sorted(main + extra, key=lambda v: v[0])
    return dict(d, review=True, lines=lines, source=key([d["cleaner"], d["status"], lines]))


def eligible(root, stage, policy, cfg):
    sample = json.loads((root / (stage + ".json")).read_bytes())
    cases = {}
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path)) as money,
    ):
        for i in sample["ids"]:
            d = read_doc(root, i)
            if not d["lines"]:
                continue
            base = primary(db, i, d, "analysis", cfg)
            if base and base[0]["role"] != "unknown":
                continue
            status = money.execute(
                "select status,cost from charges where job=?", (job_key(i, d, "analysis", cfg),)
            ).fetchone()
            if not status or status[0] not in ("ok", "invalid") or status[1] is None:
                continue
            if status[0] == "ok" and not base:
                continue
            second = additional(root, d, policy.count["analysis"])
            op = operations(i, second, cfg, policy.count)["analysis"]
            cases[i] = dict(
                source=second["source"],
                original=d["source"],
                reason=base[0]["reason"] if base else "invalid",
                **op,
            )
    return dict(
        stage=stage, binding=binding(), review=key(router.REVIEW), dataset=key(sample), cases=cases
    )


def run(root, original, stage, execute):
    policy = Policy(root)
    probe = json.loads((root / "probe.json").read_bytes())
    if probe["binding"] != binding():
        raise ValueError("wrong probe")
    cfg = policy.settings(probe["dimensions"])
    plan = eligible(root, stage, policy, cfg)
    if execute:
        if not re.fullmatch("[a-f0-9]{64}", execute):
            raise ValueError("invalid review digest")
        previous = json.loads((root / ("second-" + execute + ".json")).read_bytes())
        plan["cases"] = {int(i): plan["cases"][int(i)] for i in previous["cases"]}
    cases = plan["cases"]
    print(key(plan), len(cases), sum(c["maximum"] for c in cases.values()), flush=True)
    save(root / ("second-" + key(plan) + ".json"), plan)
    if not execute:
        return
    if key(plan) != execute:
        raise ValueError("review manifest changed")
    policy.approved = {item["job"] for item in cases.values()}
    path = root / "state/store.db"
    rows = {r["id"]: r for r in json.loads((original / "union.json").read_bytes())}

    def process(i):
        d = read_doc(root, i)
        second = additional(root, d, policy.count["analysis"])
        if job_key(i, second, "analysis", cfg) != cases[i]["job"]:
            raise ValueError("wrong review job")
        with closing(sqlite3.connect(path, timeout=30)) as db:
            if any(
                i in revoked(base / "public/revoked.json") for base in (original, root / "state")
            ) or db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                raise ValueError("withdrawn")
            try:
                value = router.perform(policy.path, cfg, "pilot", i, second, "analysis")
            except RuntimeError as err:
                if "invalid" in str(err) or "review previous" in str(err):
                    return "invalid"
                raise
            record(db, i, second, "analysis", cfg, value)
            with db:
                db.execute(
                    "insert or ignore into artifact values(?,?,?,?,?,?,?)",
                    (
                        i,
                        "review",
                        review_key(i, d, cfg),
                        cfg["analysis"],
                        0,
                        json.dumps(second),
                        now(),
                    ),
                )
            return "checked"

    with (
        closing(sqlite3.connect(path, timeout=30)) as db,
        ThreadPoolExecutor(max_workers=8) as pool,
    ):
        for j in range(0, len(cases), 10):
            part = list(cases)[j : j + 10]
            visible = verify_visibility(root, original, [rows[i] for i in part], db)
            print(
                now(), dict(Counter(pool.map(process, sorted(visible)))), policy.usage(), flush=True
            )


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("original", type=Path)
    cli.add_argument("stage", choices=["pilot", "heldout", "fresh", "challenges"])
    cli.add_argument("--execute")
    args = cli.parse_args()
    run(args.root, args.original, args.stage, args.execute)
