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


def test_period_resume(tmp_path):
    t = datetime(2026, 12, 15, 5, 50, tzinfo=UTC)
    assert slot(t).hour == 0 and slot(t + timedelta(minutes=11)).hour == 6
    db = connect(tmp_path / "one.db")
    checkpoint(db, "2026-12-15", "search", "running")
    assert not done(db, "2026-12-15", "search")
    checkpoint(db, "2026-12-15", "search", "done", {"found": 0})
    assert done(db, "2026-12-15", "search")
