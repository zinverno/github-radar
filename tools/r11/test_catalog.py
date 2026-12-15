"""Offline R11 acceptance. No external API or production credentials."""

import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from tools.r11 import router
from tools.r11.acquire import Capture
from tools.r11.analysis import analyze, neighbors, pairs
from tools.r11.cohorts import connect, observe, select
from tools.r11.documents import clean, code_summary, document
from tools.r11.publish import publish
from tools.r11.worker import checkpoint, done, slot

from github_radar.api.errors import APIError
from github_radar.api.routes.catalog import current, intersections, overview, project, report


def sample(i):
    return dict(
        id=i,
        name=f"org/p{i}",
        node=f"node{i}",
        stars=40,
        language="Python",
        created="2026-03-01",
        pushed="2026-12-01",
        observed="2026-12-15",
        tags=["web"],
        archived=False,
        disabled=False,
    )


def test_ranking_tie_and_split():
    c = object.__new__(Capture)
    c.gaps = []

    def search(phase, q, order):
        if "01-01..2026-01-02" in q:
            return 2, True, []
        return (
            1,
            False,
            [{**sample(2 if "01-01" in q else 1), "created": q.split("created:")[1][:10]}],
        )

    c.search = search
    assert [r["id"] for r in c.sweep("A", datetime(2026, 1, 2).date(), 10, 2)] == [1, 2]


def test_diversity_tie_and_private():
    items = [sample(i) for i in range(10)]
    end = "2026-12-14"
    before, _ = select([], items, set(), 1, end, False)
    alt = next(i for i in range(10) if i not in before)
    after, _ = select([], items, {alt}, 1, end)
    assert list(after) == [alt]
    assert set(select([dict(id=20, hidden=True)], items, {alt}, 1, end)[0]) == {alt}
    assert set(select([], items, {alt}, 1, end, previous=list(before), rotation=0)[0]) == set(
        before
    )


def test_source_and_labels():
    assert not clean("![Build](https://shields.io/status)\nYour project description")
    text = "Personal note-taking application for teams.\nSemantic search for archived notebooks."
    raw = text.encode()
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    d = document(text, blob, "README.MD")
    assert pairs(analyze(d["lines"])["tasks"]) == ["notes/semantic"]
    assert not pairs({"notes": 1, "semantic": 1})
    with pytest.raises(ValueError):
        document(text, "bad", "README.md")
    a = analyze([[1, "Contributor setup with Claude Code and Codex."], [2, "LLM comparison"]])
    assert a["role"] == "unknown" and a["tools"]["codex"] == "mention"
    assert analyze([[1, "An AI-powered assistant for your notes."]])["role"] == "primary"
    assert analyze([[1, "Plugin for Claude Code vs Codex"]])["tools"]["codex"] == "comparison"
    assert not clean("password=do_not_log_this_password")
    files = [
        ("package.json", '"description": "A tool for browsing local notebooks"'),
        ("vendor/cli.py", "def extract_data():"),
        (".env", "token=secret"),
    ]
    assert code_summary(files)["status"] == "insufficient"
    assert code_summary(files + [("main.py", "def search_notes():")])["status"] == "synthetic"


def test_sparse_index_and_batch_guards():
    vec = {1: {1: 1}, 2: {1: 0.8, 2: 0.6}, 3: {1: 1}}
    assert neighbors(vec)[1] == [[2, 0.8]]
    assert router.embeddings(
        [{"index": 1, "embedding": [2, 0]}, {"index": 0, "embedding": [0, 2]}], 2, 2
    ) == [[0, 1], [1, 0]]
    for v in ([0, 0], [1], [1, float("inf")], [1, float("nan")]):
        with pytest.raises(ValueError):
            router.embeddings([{"index": 0, "embedding": v}], 1, 2)
    with pytest.raises(ValueError):
        router.embeddings([{"index": 0, "embedding": [1, 1]}], 2, 2)


def test_reservations_atomic(tmp_path):
    limits = {"daily_rub": 1, "initial_rub": 5}

    def book(i):
        db = sqlite3.connect(tmp_path / "cost.db")
        try:
            router.reserve(db, str(i), "initial", 700000, limits)
        except RuntimeError:
            return False
        finally:
            db.close()
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(book, range(2))) == 1


def test_operation_version_and_uncertain(tmp_path, monkeypatch):
    cfg = dict(
        embedding="fake",
        dimensions=2,
        embedding_max_rub=0.5,
        verified_price_day=router.now()[:10],
        pilot_rub=2,
        daily_rub=2,
    )
    monkeypatch.setenv("RADAR_ROUTERAI_KEY", "offline-fixture")
    d = dict(status="author", cleaner="v1", lines=[[1, "Text, no metadata"]])
    path = tmp_path / "cost.db"
    calls = []

    def send(url, **kwargs):
        calls.append(kwargs["json"])
        if len(calls) > 1:
            raise httpx.ReadTimeout("network")
        return httpx.Response(
            200,
            json={
                "usage": {"cost": 0.01},
                "model": "fake",
                "data": [{"index": 0, "embedding": [0, 1]}],
            },
        )

    monkeypatch.setattr(httpx, "post", send)
    for stars in (1, 900):
        monkeypatch.setattr(router, "PROMPT", str(stars))
        assert router.perform(path, cfg, "pilot", 1, {**d, "stars": stars}, "embedding") == [0, 1]
    assert calls == [{"input": ["Text, no metadata"], "model": "fake"}]
    for _ in range(2):
        with pytest.raises(RuntimeError):
            router.perform(path, {**cfg, "embedding": "new"}, "pilot", 1, d, "embedding")
    assert len(calls) == 2
    assert sqlite3.connect(path).execute(
        "select sum(coalesce(cost,held)) from charges"
    ).fetchone() == (510000,)


def test_generation_and_visibility(tmp_path, monkeypatch):
    db = connect(tmp_path / "catalog.db")
    rows = {i: sample(i) for i in (1, 2, 3)}
    docs = {
        i: dict(status="author", lines=[[1, "A note-taking application"], [2, "Semantic search"]])
        for i in rows
    }
    config = {"size": 2, "rules": "test"}
    selected = {
        "a": [1, 2],
        "b": [2, 3],
        "reasons": {2: "quota", 3: "quota"},
        "summary": {"gaps": []},
    }
    rev = publish(tmp_path, db, selected, rows, docs, config)
    pointer = tmp_path / "public/active.json"
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(pointer))
    assert overview("all")["revision"] == rev
    assert intersections(rev, "notes", "semantic", "both", 0)["total"] == 1
    assert len(report(rev, True)["members"]) == 3
    assert "vector" not in project(rev, 2)["focus"]
    first = db.execute("select count(*) from artifact where operation='analysis'").fetchone()
    rows[2].update(stars=400, observed="2026-12-16", name="org/new")
    next_rev = publish(tmp_path, db, selected, rows, docs, config)
    assert next_rev != rev
    assert (
        db.execute("select count(*) from artifact where operation='analysis'").fetchone() == first
    )
    assert db.execute("select count(*) from observation where id=2").fetchone() == (2,)
    with pytest.raises(APIError):
        current(rev)
    docs[2]["lines"] = [[1, "A new source for a database platform"]]
    assert publish(tmp_path, db, selected, rows, docs, config) != next_rev
    before = pointer.read_bytes()
    with db:
        observe(db, [dict(id=2, observed="2026-12-17", hidden=True)])
    with pytest.raises(ValueError):
        publish(tmp_path, db, selected, rows, docs, config)
    assert pointer.read_bytes() == before
    with pytest.raises(APIError):
        overview("all")
    # Rolling back the pointer alone cannot bring a revoked project back.
    pointer.write_text('{"version":"' + rev + '"}')
    with pytest.raises(APIError):
        current(rev)


def test_period_resume(tmp_path):
    t = datetime(2026, 12, 15, 5, 50, tzinfo=UTC)
    assert slot(t).hour == 0 and slot(t + timedelta(minutes=11)).hour == 6
    db = connect(tmp_path / "one.db")
    checkpoint(db, "2026-12-15", "search", "running")
    assert not done(db, "2026-12-15", "search")
    checkpoint(db, "2026-12-15", "search", "done", {"found": 0})
    assert done(db, "2026-12-15", "search")


def test_status_only_counts_completed_jobs(tmp_path):
    from tools.r11.status import report as operator_report

    db = connect(tmp_path / "store.db")
    checkpoint(db, "2026-12-15T00", "discovery", "done", {"found": 0})
    checkpoint(db, "2026-12-15T06", "discovery", "running")
    state = operator_report(tmp_path)
    assert state["last_success"]["discovery"]["result"] == {"found": 0}
    assert state["unfinished"] == [("2026-12-15T06", "discovery", "running")]
    assert state["active_pointer"] is state["ledger"] is None


def test_sections_retain_source_lines():
    from tools.r11.sections import sections

    lines = [[1, "Возможности"], [4, "A small editor"], [9, "Limitations"], [12, "用途与范例"]]
    parts = list(sections(lines, 30))
    assert len(parts) > 1
    assert [line for part in parts for line in part] == lines
    assert all(sum(len(s.encode()) + 1 for _, s in part) <= 30 for part in parts)


async def test_resume_from_database_receipt():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from tools.r11.worker import prior_receipt

    from github_radar.storage.models import CollectionRunRow

    engine = create_async_engine("sqlite+aiosqlite://")
    t = datetime(2026, 12, 15, 6, tzinfo=UTC)
    async with engine.begin() as conn:
        await conn.run_sync(CollectionRunRow.__table__.create)
    async with async_sessionmaker(engine)() as session:
        run = CollectionRunRow(
            id="one",
            status="running",
            kind="refresh",
            started_at=t,
            input_json="{}",
            report_json="{}",
            requests_json="{}",
        )
        session.add(run)
        with pytest.raises(RuntimeError, match="unfinished"):
            await prior_receipt(session, t)
        run.finished_at = t
        run.status = "partial"
        with pytest.raises(RuntimeError, match="partial"):
            await prior_receipt(session, t)
        run.status = "completed"
        assert await prior_receipt(session, t) == "one"
        assert await prior_receipt(session, t + timedelta(days=1)) is None
    await engine.dispose()


def test_private_probe_and_grounding(tmp_path, monkeypatch):
    import json

    path = tmp_path / "ledger.db"
    monkeypatch.setenv("RADAR_ROUTERAI_KEY", "fixture")
    cfg = dict(
        embedding="fake",
        analysis="classifier",
        dimensions=0,
        embedding_max_rub=0.1,
        analysis_max_rub=0.3,
        pilot_rub=1,
        daily_rub=1,
        verified_price_day=router.now()[:10],
    )
    claim = dict(label="unknown", line=1, quote="notebook")
    data = dict(
        ru=claim,
        en=claim,
        product=claim,
        tasks=[],
        directions=[],
        technology=[],
        role=claim,
        claude=claim,
        codex=claim,
    )
    calls = []

    def send(url, **kwargs):
        body = kwargs["json"]
        calls.append(body["model"])
        assert "tools" not in body and not kwargs["follow_redirects"]
        result = {"usage": {"cost": 0.01}, "model": body["model"]}
        if url.endswith("/embeddings"):
            assert len(body["input"]) == 2
            result["data"] = [dict(index=1, embedding=[0, 1]), dict(index=0, embedding=[1, 0])]
        else:
            result["choices"] = [dict(message=dict(content=json.dumps(data)))]
        return httpx.Response(200, json=result)

    monkeypatch.setattr(httpx, "post", send)
    with pytest.raises(RuntimeError, match="ceiling"):
        router.probe(path, {**cfg, "pilot_rub": 0})
    assert not calls
    assert router.probe(path, cfg)["dimensions"] == 2
    assert router.probe(path, {**cfg, "dimensions": 2})["batch"] == 2
    assert calls == ["fake", "classifier"]
    with pytest.raises(ValueError, match="unverified evidence"):
        router.validate(json.dumps(data), [[1, "unrelated"]])


def test_rate_limit_retains_reservation(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    calls = []

    def fail(url, **kwargs):
        calls.append(url)
        return httpx.Response(429)

    monkeypatch.setenv("RADAR_ROUTERAI_KEY", "fixture")
    monkeypatch.setattr(httpx, "post", fail)
    config = dict(
        embedding="fake",
        dimensions=2,
        embedding_max_rub=0.1,
        pilot_rub=1,
        daily_rub=1,
        verified_price_day=router.now()[:10],
    )
    for _ in range(2):
        with pytest.raises(RuntimeError):
            router.probe(path, config)
    assert len(calls) == 1
    assert sqlite3.connect(path).execute("select held,cost,status from charges").fetchone() == (
        100000,
        None,
        "rate-limit",
    )
