"""Private-to-public acceptance. Fake provider intentionally disagrees with regex."""

import json
from datetime import UTC, datetime

import pytest
from tools.r11 import router
from tools.r11.cohorts import connect, observe
from tools.r11.pricing import CONFIG
from tools.r11.publish import key, publish, read_projection
from tools.r11.registry import job_key, record
from tools.r11.test_catalog import sample
from tools.r11.worker import checkpoint, oldest_period, queue

from github_radar.api.routes.catalog import intersections, project, projects, report


def fixture(i):
    lines = [
        [1, "A notebook to keep private notes."],
        [2, "Find text using semantic search."],
        [3, "Semantic search across local notes."],
    ]
    return dict(
        id=i,
        commit="a" * 40,
        lines=lines,
        status="author",
        cleaner="test",
        source=key(["test", "author", lines]),
    )


def test_private_registry_to_catalog(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    db = connect(tmp_path / "store.db")
    rows = {i: sample(i) for i in [1, 2, 3, 4]}
    with db:
        observe(db, rows.values())
    cfg = dict(
        CONFIG,
        dimensions=2,
        threshold=0.55,
        cluster=0.65,
        duplicate=0.999,
        intersectionFloor=0.6,
        partial=True,
    )
    config = dict(rules="test", method="router", dense=cfg)
    docs = {i: fixture(i) for i in rows}
    relation = {"label": "absent", "ref": None}
    raw = dict(
        en="Find relevant notes",
        ru="Подбор заметок",
        product="editor",
        purpose=1,
        tasks=[dict(label="notes", ref=1), dict(label="semantic", ref=2)],
        directions=[],
        technology=[],
        aiFeature=None,
        role="other",
        reason="none",
        rationale="Search",
        roleEvidence=1,
        claude=relation,
        codex=relation,
        interactions=[dict(left="notes", right="semantic", ref=3)],
    )
    for i, vector in enumerate(([1, 0], [0, 1], [0.96, 0.28]), 1):
        value = router.expand(json.dumps(raw), docs[i]["lines"])
        record(db, i, docs[i], "analysis", cfg, value)
        record(db, i, docs[i], "embedding", cfg, vector)
    assert queue(db, docs, cfg) == 2
    selection = dict(
        a=[1, 2, 3], b=[1, 2, 4], reasons={i: "fixture" for i in rows}, summary=dict(gaps=[])
    )
    from tools.r11 import publish as builder

    monkeypatch.setattr(builder, "analyze", lambda *_: pytest.fail("regex fallback"))
    monkeypatch.setattr(builder, "vectors", lambda *_: pytest.fail("sparse fallback"))
    rev = publish(tmp_path, db, selection, rows, docs, config)
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(tmp_path / "public/preview.json"))
    result = project(rev, 1)
    assert result["focus"]["role"] == "other"
    assert result["focus"]["descriptions"][0] == "Подбор заметок"
    assert [r["id"] for r in result["items"]] == [3]
    assert "embedding" not in json.dumps(result) and "vector" not in json.dumps(result)
    assert project(rev, 4)["focus"]["role"] == "pending"
    assert projects(rev, "all", "подбор", "", None, "", 0, "", 100)["total"] == 3
    assert (
        intersections(rev, "notes", "semantic", "all", 0)["items"][0]["interactions"][
            "notes/semantic"
        ]["line"]
        == 3
    )
    assert report(rev)["summary"]["statistics"]["all"]["author"]["missing"] == 1
    with pytest.raises(ValueError, match="incomplete"):
        publish(tmp_path, db, selection, rows, docs, {**config, "dense": {**cfg, "partial": False}})
    assert read_projection(tmp_path)[0]["version"] == rev
    old = [job_key(1, docs[1], op, cfg) for op in ("analysis", "embedding")]
    monkeypatch.setattr(router, "PROMPT", "new rules")
    assert old[0] != job_key(1, docs[1], "analysis", cfg)
    assert old[1] == job_key(1, docs[1], "embedding", cfg)
    assert old[1] != job_key(1, docs[1], "embedding", {**cfg, "dimensions": 4})


def test_resume_and_revocation(tmp_path):
    db = connect(tmp_path / "state.db")
    checkpoint(db, "2026-12-15", "catalog", "waiting", dict(pending=1))
    t = datetime(2026, 12, 16, 6, tzinfo=UTC)
    assert oldest_period(db, t).day == 15
    checkpoint(db, "2026-12-15", "catalog", "coverage_gaps")
    assert oldest_period(db, t) == t
    with db:
        observe(db, [sample(1)])
    cfg = dict(CONFIG, dimensions=2)
    assert queue(db, {1: fixture(1)}, cfg) == 2
    with db:
        db.execute("update project set hidden=1")
    queue(db, {}, cfg)
    assert db.execute("select distinct state from operation_queue").fetchall() == [("withdrawn",)]


def test_no_reservation_for_credential_error(tmp_path):
    class Missing:
        def credential(self):
            raise RuntimeError("credential unavailable")

    path = tmp_path / "charges"
    with pytest.raises(RuntimeError, match="credential"):
        router.perform(
            path, dict(CONFIG, policy=Missing(), dimensions=2), "pilot", 1, fixture(1), "analysis"
        )
    assert not path.exists()
