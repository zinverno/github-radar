"""One exact post-acceptance queue on the private ledger host. No recurring allowance."""

import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import Capture, now
from tools.r11.pricing import Policy
from tools.r11.publish import key, withdrawals
from tools.r11.quality import require
from tools.r11.registry import job_key, lookup, record


def claim(money, digest):
    with money:
        money.execute("begin immediate")
        money.execute("create table if not exists controlled(id integer primary key,digest text)")
        money.execute("insert or ignore into controlled values(1,?)", (digest,))
        if money.execute("select digest from controlled where id=1").fetchone() != (digest,):
            raise ValueError("automatic allowance already claimed")


def drain(db, base, files, cfg):
    permit = base / "automatic.json"
    if not permit.exists():
        return
    study = base / "acceptance"
    ticket = json.loads(permit.read_bytes())
    gate = require(study, ticket["quality"])
    if cfg["dimensions"] != gate["dimensions"] or any(
        cfg[k] != v for k, v in gate["thresholds"].items()
    ):
        raise ValueError("different automatic configuration")
    policy = Policy(study)
    policy.stage = "automatic"
    config = policy.settings(gate["dimensions"])
    jobs = ticket["jobs"]
    if not 1 <= len(jobs) <= 20 or len(set(jobs)) != len(jobs):
        raise ValueError("expected a bounded one-time queue")
    policy.approved = set(jobs)
    with closing(sqlite3.connect(policy.path)) as money:
        claim(money, key(ticket))
    for job in jobs:
        row = db.execute(
            "select id,operation,state from operation_queue where job=?", (job,)
        ).fetchone()
        if not row or row[2] != "waiting":
            continue
        i, op, _ = row
        if i not in files or op not in ("embedding", "analysis"):
            continue
        d = json.loads(files[i].read_bytes())
        if job_key(i, d, op, config) != job or d["id"] != i:
            raise ValueError("unbound automatic job")
        if not lookup(db, i, d, op, config):
            metadata = db.execute(
                "select data from observation where id=? order by at desc limit 1", (i,)
            ).fetchone()
            with tempfile.TemporaryDirectory(dir=base) as tmp:
                current = Capture(Path(tmp), 0, 1).refresh([json.loads(metadata[0])])[0]
            if current.get("hidden"):
                with db:
                    db.execute("update project set hidden=1 where id=?", (i,))
            if i in withdrawals(base / "public", db) or d["commit"] != current.get("commit"):
                continue
            value = router.perform(policy.path, config, "automatic", i, d, op)
            record(db, i, d, op, config, value)
        with db:
            db.execute("update operation_queue set state='ready',stamp=? where job=?", (now(), job))
