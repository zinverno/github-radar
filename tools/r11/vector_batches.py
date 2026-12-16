"""Batch transport for unit-1 embeddings, sharing reservations with single-item workers."""

import json
import re
import sqlite3
import time
from contextlib import closing

import httpx
from tools.r11 import registry, router
from tools.r11.flash_run import DIM
from tools.r11.publish import key

BASE = "https://routerai.ru/api/v1/"


def allocate(cost, holds):
    """Prorate one confirmed batch receipt by reserved amount, preserving every micro-RUB."""
    if not holds or min(holds) <= 0 or cost < len(holds) or cost > sum(holds):
        raise ValueError("unverified batch amount")
    remainder = cost - len(holds)
    space = sum(holds) - len(holds)
    done = 0
    values = []
    for h in holds:
        new = done + h - 1
        values.append(1 + (remainder * new // space - remainder * done // space if space else 0))
        done = new
    return values


def send(policy, cfg, db, docs):
    if policy.stage != "vectors" or cfg["dimensions"] != DIM or not 1 <= len(docs) <= 12:
        raise ValueError("invalid batch")
    path = policy.path
    token = policy.credential()
    items = []
    for i, d in docs:
        body = router.payload(cfg, d, "embedding")
        job = registry.job_key(i, d, "embedding", cfg)
        limit = policy.authorize(path, job, "embedding", body, "vectors", cfg)
        items.append((job, i, d, body["input"][0], limit))
    with closing(sqlite3.connect(path, timeout=60)) as money:
        with money:
            money.execute("begin immediate")
            money.execute("""create table if not exists embedding_batches(
                batch text primary key, jobs text, body_hash text, total integer,
                generation text)""")
            pending = []
            for item in items:
                job, i, d, text, limit = item
                if money.execute("select 1 from charges where job=?", (job,)).fetchone():
                    continue
                if db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                    raise ValueError("withdrawn")
                router._claim(money, job, "vectors", limit, cfg)
                pending.append(item)
            if not pending:
                return 0
            jobs = [v[0] for v in pending]
            batch = key(jobs)
            body = dict(body, input=[v[3] for v in pending])
            money.execute(
                "insert into embedding_batches values(?,?,?,null,null)",
                (batch, json.dumps(jobs), key(body)),
            )
        with httpx.Client(
            base_url=BASE,
            headers={"Authorization": "Bearer " + token},
            timeout=180,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            response = client.post("embeddings", json=body)
            if response.status_code != 200:
                raise RuntimeError(f"batch held HTTP {response.status_code}")
            result = response.json()
            if result["model"] != cfg["embedding"]:
                raise ValueError("wrong model")
            generation = response.headers.get("x-generation-id") or result.get("id", "")
            if not re.fullmatch(r"[a-zA-Z0-9._:-]{4,180}", generation):
                raise ValueError("missing receipt")
            values = router.embeddings(result["data"], len(jobs), DIM)
            # Preserve results across a delayed receipt. Pending is never a cache hit.
            with money:
                money.execute(
                    "update embedding_batches set generation=? where batch=?", (generation, batch)
                )
                for (job, i, *_), value in zip(pending, values, strict=True):
                    money.execute(
                        "update charges set value=? where job=? and status='pending'",
                        (json.dumps(value), job),
                    )
                    money.execute(
                        "insert into usage values(?,?,?,?,?,null,null,?)",
                        (
                            job,
                            "embedding",
                            i,
                            cfg["embedding"],
                            str(result.get("provider", ""))[:50],
                            "batch",
                        ),
                    )
            cost = settle(client, money, batch, generation, cfg["embedding"])
            if not cost:
                raise RuntimeError("batch awaiting confirmation")
        for (_, i, d, *_), value in zip(pending, values, strict=True):
            registry.record(db, i, d, "embedding", cfg, value)
        return len(pending)


def settle(client, money, batch, generation, model):
    for delay in (0.4, 1, 3, 6):
        time.sleep(delay)
        try:
            resp = client.get("generation", params={"id": generation}, timeout=30)
        except httpx.HTTPError:
            continue
        if resp.status_code != 200:
            continue
        rec = resp.json()["data"]
        if (
            rec["id"] != generation
            or rec.get("model", model) != model
            or rec.get("currency", "RUB") != "RUB"
        ):
            raise ValueError("unverified receipt")
        total = router.amount(rec["total_cost"])
        with money:
            money.execute("begin immediate")
            jobs = json.loads(
                money.execute(
                    "select jobs from embedding_batches where batch=? and generation=?",
                    (batch, generation),
                ).fetchone()[0]
            )
            holds = [
                money.execute(
                    """select held from charges where job=? and status='pending'
                      and phase='vectors' and value is not null""",
                    (j,),
                ).fetchone()[0]
                for j in jobs
            ]
            for j, part in zip(jobs, allocate(total, holds), strict=True):
                money.execute("update charges set cost=?,status='ok' where job=?", (part, j))
                money.execute("insert into receipt values(?,?)", (j, generation))
            money.execute("update embedding_batches set total=? where batch=?", (total, batch))
        return total
    return None


def reconcile(client, money, model):
    """Only GET receipts. Never regenerate a lost response or free an anonymous hold."""
    for batch, generation in money.execute(
        "select batch,generation from embedding_batches "
        "where total is null and generation is not null"
    ).fetchall():
        settle(client, money, batch, generation, model)
    for job, generation, held in money.execute(
        """select job,id,held from charges join receipt using(job)
        where phase='vectors' and status='uncertain' and cost is null"""
    ).fetchall():
        response = client.get("generation", params={"id": generation}, timeout=30)
        if response.status_code != 200:
            continue
        rec = response.json()["data"]
        if (
            rec["id"] != generation
            or rec.get("model") != model
            or rec.get("currency", "RUB") != "RUB"
        ):
            raise ValueError("unverified single receipt")
        cost = router.amount(rec["total_cost"])
        if not 0 < cost <= held:
            raise ValueError("unexpected settlement")
        with money:
            money.execute(
                """update charges set cost=?,status='invalid' where job=? and phase='vectors'
                   and status='uncertain' and cost is null and (value is null or value='null')""",
                (cost, job),
            )
