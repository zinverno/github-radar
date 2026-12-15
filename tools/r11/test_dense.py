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
    cfg["witnesses"] = {
        "1": dict(
            source=docs[1]["source"],
            analysis=docs[1]["source"],
            tasks=dict(notes=1, semantic=2),
            links={"notes/semantic": 3},
        )
    }
    relation = "absent"
    raw = dict(
        en="Find relevant notes",
        ru="Подбор заметок",
        product="editor",
        purpose=1,
        tasks=[dict(label="notes", ref=1), dict(label="semantic", ref=2)],
        directions=[],
        technology=[],
        decision="no_ai_claim",
        rationale="Search",
        evidence=1,
        claude=relation,
        codex=relation,
        link=3,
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
    assert intersections(rev, "notes", "semantic", "all", 0)["total"] == 1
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
    from tools.r11.registry import informative, projected, witnesses

    assert not informative("</picture>") and witnesses(tmp_path) == {}
    cfg["witnesses"]["1"]["tasks"]["notes"] = 400
    with pytest.raises(ValueError, match="lacks evidence"):
        projected(db, 1, docs[1], cfg)
    cfg["witnesses"]["1"]["tasks"]["notes"] = 1
    assert not projected(db, 2, docs[2], cfg)["extra"]["tasksChecked"]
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
    with pytest.raises(ValueError, match="identity"):
        queue(db, {1: fixture(2)}, cfg)
    assert queue(db, {1: dict(id=1, status="insufficient")}, cfg) == 0
    assert db.execute("select distinct state from operation_queue").fetchall() == [("superseded",)]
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


def test_full_run_blocked_before_credentials_and_one_automatic_queue(tmp_path, monkeypatch):
    from tools.r11 import batch, quality
    from tools.r11.drain import claim

    decision = {"passed": False, "checks": {"roles": False}}
    monkeypatch.setattr(quality, "measure", lambda _: decision)
    with pytest.raises(ValueError, match="quality"):
        batch.execute(tmp_path, tmp_path, "initial", "x", quality=key(decision))
    decision["passed"] = True
    with pytest.raises(ValueError, match="quality"):
        batch.execute(tmp_path, tmp_path, "initial", "x", quality="old")
    db = connect(tmp_path / "ledger")
    claim(db, "first")
    claim(db, "first")
    with pytest.raises(ValueError, match="claimed"):
        claim(db, "second")


def test_comparison_claim_is_checked_even_if_role_is_correct():
    from tools.r11.cases import CASES
    from tools.r11.plan import binding
    from tools.r11.quality import legacy_positions as position_checks

    jobs = [
        dict(case=i, pos=n, job=f"{i}-{n}", maximum=1, tokens=1)
        for i in range(len(CASES))
        for n in (0, 6, 18, 70)
    ]
    rows = [
        dict(
            **j,
            role=CASES[j["case"]][1],
            claude={5: "mention", 6: "comparison"}.get(j["case"], "absent"),
            codex="comparison" if j["case"] == 6 else "absent",
        )
        for j in jobs
    ]
    panel = dict(cases=rows, manifest=key([jobs, binding()]))
    assert position_checks(panel, panel)["toolErrors"] == []
    rows[25]["claude"] = "support"
    assert position_checks(panel, panel)["toolErrors"] == [[6, 6]]
    rows.pop()
    with pytest.raises(ValueError, match="unbound"):
        position_checks(panel, panel)


def test_unknown_and_errors_count_against_recall():
    from tools.r11.quality import metrics

    result = metrics(
        [
            ("auxiliary", "primary"),
            ("other", "error"),
            ("primary", "unknown"),
            ("primary", "primary"),
            ("unknown", "other"),
        ]
    )
    assert result["n"] == 4 and result["accuracy"] == 0.25
    assert result["matrix"]["other"]["error"] == 1
    assert result["macroF1"] == pytest.approx(1 / 6)


def test_second_reading_separates_sources_and_cached_vectors(tmp_path):
    from tools.r11.registry import lookup, projected, review_key

    db = connect(tmp_path / "store")
    d = fixture(1)
    cfg = dict(CONFIG, dimensions=2)
    extra = [[170, "Notebook with optional model assistance."]]
    alternate = dict(d, review=True, lines=extra, source=key(["test", "author", extra]))
    response = dict(
        ru="Блокнот",
        en="Notebook",
        product="editor",
        purpose=1,
        evidence=1,
        decision="optional_ai",
        rationale="Optional assistance",
        tasks=[],
        directions=[],
        technology=[],
        link=0,
        claude="absent",
        codex="absent",
    )
    with db:
        observe(db, [sample(1)])
    record(db, 1, d, "embedding", cfg, [1, 0])
    record(db, 1, alternate, "analysis", cfg, router.expand(json.dumps(response), extra))
    with db:
        db.execute(
            "insert into artifact values(?,?,?,?,?,?,?)",
            (1, "review", review_key(1, d, cfg), cfg["analysis"], 0, json.dumps(alternate), "now"),
        )
    x = projected(db, 1, d, cfg)
    assert x["role"] == "auxiliary" and x["evidence"]["ai"] == 170
    assert x["extra"]["reviewed"] and x["extra"]["analysisSource"] == alternate["source"]
    assert lookup(db, 1, d, "embedding", cfg)[0] == [1, 0]
    with db:
        db.execute(
            "update artifact set data=? where operation='review'",
            (json.dumps(dict(alternate, lines=d["lines"])),),
        )
    with pytest.raises(ValueError, match="unbound"):
        projected(db, 1, d, cfg)
