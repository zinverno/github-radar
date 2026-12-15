"""One source-bound adjudication, common to pilot, initial and queue."""

import json
import sqlite3
from contextlib import closing

from tools.r11 import decisions, router
from tools.r11.acquire import now
from tools.r11.pricing import quote
from tools.r11.publish import key
from tools.r11.registry import analysis_document, job_key, lookup
from tools.r11.unseen import full


def receipt(money, job):
    row = money.execute(
        "select status,cost,value,stamp from charges where job=?", (job,)
    ).fetchone()
    if not row:
        return "missing", None, None
    status, cost, value, stamp = row
    if status in ("ok", "invalid") and not cost:
        raise ValueError("unsettled response")
    return status, json.loads(value) if status == "ok" else None, stamp


def question(d, raw, count, kind, version=decisions.SECOND):
    lines = decisions.context(raw, d["lines"], count)
    clean = d["cleaner"] + "-" + version
    return dict(
        d, cleaner=clean, dispute=kind, lines=lines, source=key([clean, d["status"], lines])
    )


def estimate(i, doc, cfg):
    body = router.payload(cfg, doc, "analysis")
    n, maximum = quote("analysis", body, cfg["policy"].count["analysis"], cfg["rates"]["analysis"])
    return dict(job=job_key(i, doc, "analysis", cfg), tokens=n, maximum=maximum)


def eligible(db, money, root, d, cfg):
    """Evaluate every settled role, independent of ground truth and cohort."""
    i = d["id"]
    raw = full(root, d)
    chosen = analysis_document(db, i, d, cfg)
    hit = lookup(db, i, d, "analysis", cfg)
    first = job_key(i, chosen, "analysis", cfg)
    status, base, stamp = receipt(money, first)
    if base != (hit[0] if hit else None):
        raise ValueError("primary receipt mismatch")
    why = decisions.reasons(raw, base)
    extra = None
    if why and why != ["no_purpose"] and status in ("ok", "invalid"):
        kind = "role" if base and base["ru"] and base["en"] and base["product"] else "card"
        extra = question(d, raw, cfg["policy"].count["analysis"], kind)
        # A paid v1 attempt (including a provider failure) consumes the one
        # permitted question. Replay its exact body and retain its version.
        prior = question(d, raw, cfg["policy"].count["analysis"], kind, "question-1")
        if receipt(money, job_key(i, prior, "analysis", cfg))[0] != "missing":
            extra = prior
        if not extra["lines"]:
            extra = None
            why = ["no_purpose"]
    return (
        raw,
        base,
        extra,
        dict(
            first=first,
            firstStatus=status,
            stamp=stamp,
            prior=key(base),
            before=base["role"] if base else "error",
            why=why,
            source=d["source"],
            fullText=key(raw),
            version=decisions.version(),
        ),
    )


def decision_key(i, d, cfg):
    return key([job_key(i, d, "analysis", cfg), d.get("source_hash"), cfg["decision"]])


def final(db, i, d, cfg):
    if cfg["decision"] != decisions.version():
        raise ValueError("stale decision rules")
    cache = decision_key(i, d, cfg)
    row = db.execute(
        "select data,created from artifact where id=? and operation='decision' "
        "and cache_key=? and model=? and dimensions=0",
        (i, cache, cfg["analysis"]),
    ).fetchone()
    if not row:
        return None
    data = json.loads(row[0])
    obj = data["entry"]
    if (
        data["digest"] != key(obj)
        or obj["source"] != d["source"]
        or obj["version"] != cfg["decision"]
    ):
        raise ValueError("corrupt final decision")
    return obj, row[1]


def resolve(db, money, root, d, cfg, *, store=False):
    """Replay exact requests from the private ledger. An unresolved dispute is not a pair."""
    i = d["id"]
    raw, base, extra, trace = eligible(db, money, root, d, cfg)
    state = trace["firstStatus"]
    second = None
    if extra:
        job = job_key(i, extra, "analysis", cfg)
        state, second, stamp = receipt(money, job)
        trace.update(
            question=job,
            questionVersion=extra["cleaner"],
            context=extra["lines"],
            second=second,
            secondAt=stamp,
        )
    if state == "missing":
        return None
    value, claims = None, {}
    if state == "ok":
        value, claims = decisions.resolve(base, raw, second)
        if not value:
            raise ValueError("missing decision")
        value = router.validate(json.dumps(value), raw)
    obj = dict(**trace, value=value, claims=claims, status=state)
    if store:
        with db:
            db.execute(
                "insert or ignore into artifact values(?,?,?,?,?,?,?)",
                (
                    i,
                    "decision",
                    decision_key(i, d, cfg),
                    cfg["analysis"],
                    0,
                    json.dumps(dict(entry=obj, digest=key(obj)), ensure_ascii=False),
                    now(),
                ),
            )
    hit = final(db, i, d, cfg)
    if not hit or hit[0] != obj:
        raise ValueError("unverified decision")
    return obj


def apply(db, root, d, cfg, allowed):
    policy = cfg["policy"]
    with closing(sqlite3.connect(policy.path)) as money:
        _, _, extra, _ = eligible(db, money, root, d, cfg)
        if extra:
            job = job_key(d["id"], extra, "analysis", cfg)
            if receipt(money, job)[0] == "missing":
                if job not in allowed:
                    return None
                policy.approved.add(job)
                try:
                    router.perform(policy.path, cfg, policy.stage, d["id"], extra, "analysis")
                except RuntimeError as err:
                    if "provider result requires review" not in str(err):
                        raise
        return resolve(db, money, root, d, cfg, store=True)
