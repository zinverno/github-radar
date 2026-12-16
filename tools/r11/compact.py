"""Private, block-scoped binary review. No general Pro or recurring payment authority."""

import json
import sqlite3
import time
from contextlib import closing

import httpx
from tools.r11 import negative, review, router
from tools.r11.pricing import PRO, Policy
from tools.r11.publish import key
from tools.r11.unseen import read


class Compact(Policy):
    def __init__(self, root, phase, registration, block, jobs):
        super().__init__(root, pro=True)
        self.stage = phase
        self.root = root
        self.registration = registration
        self.block = block
        self.jobs = {s: key(v) for s, v in jobs.items()}

    def authorize_review(self, i, spec):
        frozen = read(self.root, "r119-freeze")
        group = read(self.root, self.block)
        phase = self.stage
        if (
            phase not in ("pilot", "initial")
            or key(frozen) != self.registration
            or group["registration"] != self.registration
            or group["phase"] != phase
            or group["ids"] not in frozen["blocks"][phase]
            or str(i) not in group["ids"]
            or group["jobs"] != self.jobs
            or self.jobs.get(str(i)) != key(spec)
            or len(self.jobs) > len(group["ids"]) * frozen["quota"] // 150
            or frozen["pro"] != PRO
            or frozen["operation"] != negative.VERSION
        ):
            raise ValueError("unapproved negative check")
        if phase == "initial":
            gate = read(self.root, "quality-r119")
            if (
                not gate["passed"]
                or not all(gate["checks"].values())
                or gate["registration"] != self.registration
                or read(self.root, "r119-initial") != dict(gate=key(gate), plan=frozen["initial"])
            ):
                raise ValueError("bulk not admitted")
        body = negative.body(spec["packet"])
        n = self.count["analysis"](negative.dump(body)) + 256
        if n != spec["tokens"] or spec["maximum"] != negative.maximum(n):
            raise ValueError("modified price")
        with self.lock:
            self.refresh()
        return body


def cached(db, i, phase, spec, after, raw):
    job = spec["job"]
    status, obj, at = review.receipt(db, job)
    if status == "missing":
        return None
    row = db.execute("select phase,held,cost from charges where job=?", (job,)).fetchone()
    if row[:2] != (phase, spec["maximum"]) or at <= after or (row[2] or 0) > row[1]:
        raise ValueError("wrong settlement")
    usage = db.execute(
        "select repo,operation,model,provider,input,output from usage where job=?", (job,)
    ).fetchone()
    if status == "ok":
        if (
            not usage
            or usage[:4] != (i, negative.VERSION, PRO["analysis"], "Relace")
            or not 0 < usage[4] <= spec["tokens"]
            or not 0 < usage[5] <= negative.OUTPUT
        ):
            raise ValueError("unbound Pro response")
        negative.parse(negative.dump(obj), spec["packet"], raw)
    return dict(status=status, result=obj, receipt=key([review.payment(db, job), usage]))


def settle(db, job, i, spec, raw, body, token):
    """A pending hold survives loss of this process. Never repost after dispatch."""
    value = usage = cost = None
    status = "uncertain"
    reason = "transport"
    try:
        headers = {"Authorization": "Bearer " + token}
        response = httpx.post(
            "https://routerai.ru/api/v1/chat/completions",
            headers=headers,
            json=body,
            timeout=100,
            follow_redirects=False,
            trust_env=False,
        )
        if response.status_code != 200:
            status = "rate-limit" if response.status_code == 429 else "http-error"
            return
        data = response.json()
        info = data["usage"]
        if "cost" not in info:
            generation = response.headers.get("x-generation-id") or data["id"]
            if not isinstance(generation, str) or not 4 <= len(generation) <= 180:
                raise ValueError("missing receipt")
            with db:
                db.execute("create table if not exists receipt(job text primary key,id text)")
                db.execute("insert into receipt values(?,?)", (job, generation))
            for delay in (0.25, 1, 3):
                time.sleep(delay)
                check = httpx.get(
                    "https://routerai.ru/api/v1/generation",
                    params={"id": generation},
                    headers=headers,
                    timeout=15,
                    trust_env=False,
                )
                if check.status_code == 200:
                    receipt = check.json()["data"]
                    if (
                        receipt["id"] != generation
                        or receipt.get("model", PRO["analysis"]) != PRO["analysis"]
                    ):
                        raise ValueError("wrong receipt")
                    info["cost"] = receipt["total_cost"]
                    break
        if info.get("currency", "RUB") != "RUB" or not router.amount(info["cost"]):
            raise ValueError("unknown price")
        cost = router.amount(info["cost"])
        status = "invalid"
        reason = "route"
        provider = str(data.get("provider", ""))[:50]
        usage = (
            job,
            negative.VERSION,
            i,
            PRO["analysis"],
            provider,
            info.get("prompt_tokens"),
            info.get("completion_tokens"),
        )
        if (
            data["model"] != PRO["analysis"]
            or provider != "Relace"
            or cost > spec["maximum"]
            or not 0 < usage[-2] <= spec["tokens"]
            or not 0 < usage[-1] <= negative.OUTPUT
        ):
            return
        (choice,) = data["choices"]
        reason = "incomplete"
        if choice["finish_reason"] != "stop":
            return
        reason = "evidence-or-schema"
        value = negative.parse(choice["message"]["content"], spec["packet"], raw)
        status, reason = "ok", "received"
    except (ValueError, TypeError, KeyError, IndexError, httpx.HTTPError, ArithmeticError):
        pass
    finally:
        with db:
            if usage:
                db.execute("insert into usage values(?,?,?,?,?,?,?,?)", (*usage, reason))
            changed = db.execute(
                "update charges set status=?,cost=?,value=? where job=? and status='pending'",
                (status, cost, json.dumps(value) if value else None, job),
            )
            if changed.rowcount != 1:
                raise ValueError("lost reservation")


def submit(p, i, spec, raw, after):
    body = p.authorize_review(i, spec)
    with closing(sqlite3.connect(p.path, timeout=60)) as db:
        if cached(db, i, p.stage, spec, after, raw):
            return
        token = p.credential()
        job = spec["job"]
        if router.reserve(db, job, p.stage, spec["maximum"], p.cfg) is None:
            settle(db, job, i, spec, raw, body, token)
