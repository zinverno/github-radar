"""One private host timer. Candidate generation is separate from release approval."""

import asyncio
import fcntl
import json
import os
import tomllib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from tools.r11.acquire import Capture, now, save
from tools.r11.analysis import content
from tools.r11.cohorts import compose, connect, observe
from tools.r11.documents import CLEAN, alternatives, collect, needs_alternative
from tools.r11.publish import assemble, key, withdrawals

from github_radar.config.settings import GitHubRequestLimits


def slot(at):
    t = at.astimezone(UTC)
    return t.replace(hour=t.hour // 6 * 6, minute=0, second=0, microsecond=0)


def done(db, period, task):
    return (
        db.execute(
            'select 1 from job where period=? and task=? and state="done"', (period, task)
        ).fetchone()
        is not None
    )


def checkpoint(db, period, task, state, details=None):
    with db:
        db.execute(
            """insert into job values(?,?,?,?,?,?)
        on conflict(period,task) do update set finished=excluded.finished,
        state=excluded.state,cursor=excluded.cursor""",
            (period, task, now(), now() if state == "done" else None, state, json.dumps(details)),
        )


async def prior_receipt(session, t):
    """A restored local state file must not cause another PostgreSQL attempt."""
    from github_radar.storage.models import CollectionRunRow

    unfinished = await session.scalar(
        select(CollectionRunRow.id)
        .where((CollectionRunRow.status == "running") | CollectionRunRow.finished_at.is_(None))
        .limit(1)
    )
    if unfinished:
        raise RuntimeError("review unfinished collection receipt")
    current = await session.scalar(
        select(CollectionRunRow)
        .where(
            CollectionRunRow.kind == "refresh",
            CollectionRunRow.started_at >= t.replace(hour=0),
        )
        .order_by(CollectionRunRow.started_at.desc())
        .limit(1)
    )
    if current and current.status != "completed":
        raise RuntimeError("review partial collection receipt")
    return current.id if current else None


def discovery(db, base, t):
    period = t.isoformat()
    if done(db, period, "discovery"):
        return
    checkpoint(db, period, "discovery", "running")
    github = Capture(base / "search" / t.strftime("%Y%m%d%H"), search=12, reads=0)
    # A reserve sample, deliberately not an exhaustive rank query.
    rows = {}
    for sort in ("updated", "stars"):
        for field in ("created", "pushed"):
            since = (t - timedelta(hours=12)).date()
            q = f"is:public archived:false fork:false {field}:{since}..{t.date()}"
            _, partial, items = github.search("overlap", q, sort=sort)
            if partial:
                raise ValueError("incomplete discovery")
            for x in items:
                rows[x["id"]] = x
    with db:
        new = sum(not db.execute("select 1 from project where id=?", (i,)).fetchone() for i in rows)
        observe(db, rows.values())
        checkpoint(db, period, "discovery", "done", dict(found=len(rows), new=new))


def reuse_author(db, docs, rows, fresh):
    """Only reuse an author's text after this run verified visibility and commit."""
    docs.mkdir(mode=0o700, exist_ok=True)
    for r in fresh:
        i = r["id"]
        path = docs / f"{i}.json"
        if i not in rows or r.get("hidden") or not r.get("commit") or path.exists():
            continue
        for source, raw in db.execute(
            """select d.source,d.data from document d join project p on p.id=d.id
               where d.id=? and d.sha=? and p.hidden=0""",
            (i, r["commit"]),
        ):
            doc = json.loads(raw)
            if doc["status"] != "author" or doc.get("cleaner") != CLEAN:
                continue
            if (
                doc["id"] != i
                or doc["commit"] != r["commit"]
                or key([CLEAN, "author", content(doc["lines"])]) != source
            ):
                raise ValueError("invalid cached document")
            save(path, doc)
            break


def oldest_period(db, t):
    prior = db.execute(
        """select min(period) from job where task='catalog'
       and state in ('running','waiting') and period<=?""",
        (str(t.date()),),
    ).fetchone()[0]
    return datetime.combine(date.fromisoformat(prior), t.timetz()) if prior else t


def queue(db, docs, cfg):
    from tools.r11.registry import is_flash, job_key, lookup

    pending = 0
    with db:
        db.execute("""create table if not exists operation_queue(
         job text primary key,id integer,operation text,source text,sha text,
         state text,stamp text)""")
        db.execute(
            "create index if not exists queue_project on operation_queue(id,operation,state)"
        )
        for i, path in docs.items():
            d = json.loads(path.read_bytes()) if isinstance(path, Path) else path
            if d["id"] != i:
                raise ValueError("queue identity")
            if not d.get("lines") or d["status"] not in ("author", "synthetic"):
                db.execute(
                    "update operation_queue set state='superseded' where id=? and state='waiting'",
                    (i,),
                )
                continue
            if db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                raise ValueError("queue visibility")
            db.execute(
                "insert or ignore into document values(?,?,?,?)",
                (
                    i,
                    d.get("analysis_hash", d["source"]),
                    d["commit"],
                    json.dumps(d, ensure_ascii=False),
                ),
            )
            jobs = {}
            for op in ("analysis", "embedding"):
                jobs[op] = (
                    job_key(i, d, op, cfg),
                    "ready" if lookup(db, i, d, op, cfg) else "waiting",
                )
            if is_flash(cfg):
                db.execute(
                    "update operation_queue set state='superseded' where id=? "
                    "and operation='decision' and state in ('waiting','failed')",
                    (i,),
                )
                for op, (job, state) in jobs.items():
                    if state == "waiting" and (
                        job in cfg.get("blocked", {})
                        or db.execute(
                            "select 1 from operation_queue where job=? and state='failed'", (job,)
                        ).fetchone()
                    ):
                        jobs[op] = job, "failed"
            elif cfg.get("decision"):
                from tools.r11.review import decision_key, final

                entry = final(db, i, d, cfg)
                if entry or jobs["analysis"][1] == "ready":
                    state = "waiting"
                    if entry and entry[0].get("secondStatus") != "missing":
                        from tools.r11.claims import filter_card

                        record = cfg.get("audits", {}).get(str(i))
                        ready = entry[0]["status"] == "ok"
                        if "audits" in cfg and entry[0]["value"]:
                            ready = filter_card(entry[0], record)[1]
                        state = "ready" if ready else "failed"
                    jobs["decision"] = decision_key(i, d, cfg), state
                    if entry and jobs["analysis"][1] != "ready":
                        jobs["analysis"] = (
                            jobs["analysis"][0],
                            "recovered" if entry[0]["value"] else "rejected",
                        )
                else:
                    db.execute(
                        "update operation_queue set state='superseded' where id=? "
                        "and operation='decision' and state='waiting'",
                        (i,),
                    )
            for op, (job, status) in jobs.items():
                pending += status in ("waiting", "failed")
                db.execute(
                    """update operation_queue set state='superseded'
                 where id=? and operation=? and job<>? and state='waiting'""",
                    (i, op, job),
                )
                db.execute(
                    """insert into operation_queue values(?,?,?,?,?,?,?)
                 on conflict(job) do update set state=excluded.state,sha=excluded.sha,
                    source=excluded.source""",
                    (
                        job,
                        i,
                        op,
                        d.get("analysis_hash", d["source"]) if op == "analysis" else d["source"],
                        d["commit"],
                        status,
                        now(),
                    ),
                )
        db.execute(
            "update operation_queue set state='withdrawn' where id in "
            "(select id from project where hidden=1)"
        )
    return pending


def extend_pool(db, t, previous, core, daily_pool):
    for (i,) in db.execute(
        """select distinct id from observation where at>=?""",
        ((t - timedelta(hours=30)).isoformat(),),
    ).fetchall():
        if i not in previous:
            last = db.execute(
                "select data from observation where id=? order by at desc limit 1", (i,)
            ).fetchone()
            r = json.loads(last[0])
            if r.get("node"):
                daily_pool.append(r)
    extras = []
    for i in set(previous) - {r["id"] for r in core}:
        last = db.execute(
            "select data from observation where id=? order by at desc limit 1", (i,)
        ).fetchone()
        if last and json.loads(last[0]).get("node"):
            extras.append(json.loads(last[0]))
    return extras


def daily(db, base, t, config):
    t = oldest_period(db, t)
    period = str(t.date())
    if db.execute(
        "select 1 from job where period=? and task='catalog' "
        "and state in ('done','coverage_gaps','preview')",
        (period,),
    ).fetchone():
        return
    checkpoint(db, period, "catalog", "running")
    root = base / "days" / period
    end = t.date() - timedelta(days=1)
    final = base / "annual-2026.json"
    a = Capture(root / "a", search=config["search"] - 88, reads=0)
    if final.exists():
        save(root / "a/top.json", json.loads(final.read_bytes()))
    elif not (root / "a/top.json").exists():
        a.top(min(end, date(2026, 12, 31)), config["size"])
        if end >= date(2026, 12, 31):
            ranking = json.loads((root / "a/top.json").read_bytes())
            if not ranking["gaps"]:
                save(final, ranking)
    if end.year > 2026:
        save(root / "radar-end.json", str(end))
    b = Capture(root / "b", search=88, reads=0)
    if not (root / "b/reserve.json").exists():
        b.reserve(end)
    # Carry prior members even when they fall off the first page of search.
    # A crash after writing an edition must not apply another rotation on resume.
    prior = root / "previous.json"
    if not prior.exists():
        ids = db.execute("""select m.id from member m where cohort='b'
            and rev=(select rev from edition order by created desc limit 1) order by rank""")
        save(prior, [i for (i,) in ids])
    previous = json.loads(prior.read_bytes())
    core = json.loads((base / "core.json").read_bytes())
    # A resumed run must not treat observations written by its own reader
    # as a new discovery. Recheck visibility even when the candidate IDs are pinned.
    pool_file = root / "candidates.json"
    if not pool_file.exists():
        pool = json.loads((root / "b/reserve.json").read_bytes())
        extras = extend_pool(db, t, previous, core, pool)
        save(pool_file, dict(pool=pool, extras=extras))
    candidates = json.loads(pool_file.read_bytes())
    daily_pool = candidates["pool"]
    extras = candidates["extras"]

    def record(batch):
        with db:
            observe(db, batch)
        if any(r.get("hidden") for r in batch):
            withdrawals(base / "public", db)

    def withdraw(i):
        record([dict(id=i, hidden=True, observed=now())])

    reader = Capture(root / "core", search=0, reads=150)
    fresh = reader.refresh(core + sorted(extras, key=lambda r: r["id"]), on_batch=record)
    save(root / "core/fresh.json", fresh[: len(core)])
    hidden = withdrawals(base / "public", db)
    save(
        root / "b/reserve.json",
        list(
            {r["id"]: r for r in daily_pool + fresh[len(core) :] if r["id"] not in hidden}.values()
        ),
    )
    save(root / "hidden.json", sorted(hidden))
    _, rows = compose(root, config["size"], previous, config["rotation"])
    docs = root / "docs"
    if config.get("method") == "router":
        from tools.r11.rotation import dense_daily

        return dense_daily(db, base, root, period, rows, config, previous, withdraw)
    reuse_author(db, docs, rows, fresh)
    inputs = list(rows.values())
    client = collect(docs, inputs, config["reads"] - 150, on_unavailable=withdraw)
    alternatives(client, docs, inputs, 150, on_unavailable=withdraw)
    pending = 0
    for r in inputs:
        path = docs / f"{r['id']}.json"
        if not path.exists() or needs_alternative(json.loads(path.read_bytes())):
            pending += 1
    changed = hidden != withdrawals(base / "public", db)
    if pending or changed:
        checkpoint(db, period, "catalog", "waiting", dict(pending=pending, reselect=changed))
        return
    version = assemble(root, config, previous, base / "store.db")
    selected = json.loads((root / "selection.json").read_bytes())
    checkpoint(
        db,
        period,
        "catalog",
        "coverage_gaps" if selected["summary"]["gaps"] else "done",
        dict(
            revision=version,
            entered=sorted(set(selected["b"]) - set(previous)),
            exited=sorted(set(previous) - set(selected["b"])),
            coverage_gaps=bool(selected["summary"]["gaps"]),
        ),
    )


async def run(base):
    from tools.r11.rotation import configuration

    from github_radar.discovery.planning import ExecutionLimits
    from github_radar.github.client import GitHubClient
    from github_radar.services.automation import CollectorCredentials, check_collector_role
    from github_radar.services.collection import CollectionService
    from github_radar.storage.collection import locked_collection_session

    config = configuration(base, tomllib.loads(Path("config/r11.toml").read_text()))
    if not (
        0 < config["size"] <= 3000
        and 88 < config["search"] <= 500
        and 150 < config["reads"] <= 3000
    ):
        raise ValueError("review collection limits")
    credentials = CollectorCredentials.from_environment(os.environ)
    if not credentials.token:
        raise RuntimeError("missing collector token")
    os.environ["RADAR_GITHUB_TOKEN"] = credentials.token
    t = slot(datetime.now(UTC))
    db = connect(base / "store.db")
    engine = credentials.engine()
    try:
        async with locked_collection_session(engine) as session:
            await check_collector_role(session)
            withdrawals(base / "public", db)
            receipt = await prior_receipt(session, t)
            await session.commit()
            discovery(db, base, t)
            # Keep the existing observation receipts on the isolated collector database.
            period = str(t.date())
            if receipt and not done(db, period, "refresh"):
                checkpoint(db, period, "refresh", "done", dict(receipt=receipt, recovered=True))
            if not done(db, period, "refresh"):
                prior = db.execute(
                    'select state from job where period=? and task="refresh"', (period,)
                ).fetchone()
                if prior:
                    raise RuntimeError("review interrupted PostgreSQL receipt")
                checkpoint(db, period, "refresh", "running")
                limits = GitHubRequestLimits(
                    total=340, repository_details=340, search=0, contributors=0, profiles=0
                )
                async with GitHubClient(credentials.settings(limits)) as client:
                    result = await CollectionService(client, session).run(
                        "refresh",
                        limits=ExecutionLimits(max_repositories=300, max_seconds=1800),
                        contributors_limit=0,
                        fetch_profiles=False,
                        min_refresh_hours=24,
                    )
                if result.status != "completed":
                    raise RuntimeError("review refresh receipt")
                checkpoint(
                    db,
                    period,
                    "refresh",
                    "done",
                    dict(receipt=result.run_id, snapshots=result.observations_inserted),
                )
            daily(db, base, t, config)
    finally:
        db.close()
        await engine.dispose()


if __name__ == "__main__":
    os.umask(0o077)
    base = Path(os.environ["RADAR_STATE"])
    with (base / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.environ.get("RADAR_STAND") == "two-ticks":
            from tools.r11.stand import tick

            tick(base, checkpoint, queue)
        else:
            asyncio.run(run(base))
