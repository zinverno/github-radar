"""Synthetic fixtures only. No provider, visibility API or private models required."""

import json
import sqlite3
from types import SimpleNamespace

import pytest
from tools.r11 import claims, flash, flash_gate, flash_run, registry, router
from tools.r11.cohorts import connect, observe
from tools.r11.pricing import CONFIG, FLASH
from tools.r11.publish import key, publish
from tools.r11.test_catalog import sample
from tools.r11.test_dense import fixture
from tools.r11.worker import queue

from github_radar.api.errors import APIError
from github_radar.api.routes.catalog import intersections, project, projects, report


def doc(i=1):
    d = fixture(i)
    return flash.prepare(d, d["lines"] + [[7, "Contributors run tests with Codex."]], len)


def answer():
    return dict(
        purpose=[1, 2],
        product="notebook",
        ru="Редактор заметок.",
        en="A notebook.",
        basis=[1],
        justification="Notes are the primary purpose.",
        role="other",
        tasks=[dict(label="notes", ref=1), dict(label="semantic", ref=2)],
        technology=[],
        directions=[],
        claude=[],
        codex=[dict(relation="mention", ref=4)],
        together=3,
    )


def note(d, rejected=()):
    entry = flash.expand(answer(), d)
    record = dict(
        at="tomorrow",
        reviewer="fixture",
        proof=claims.evidence(entry),
        fields={
            k: dict(verdict="rejected" if k in rejected else "supported", reason="test fixture")
            for k in claims.inventory(entry)
        },
    )
    return dict(record, digest=key(record))


def test_single_response_and_independent_window():
    d = doc()
    payload = flash.body(dict(d, name="DO_NOT_SEND", stars=23456789, tags=["DO_NOT_SEND"]))
    assert payload["model"] == FLASH["analysis"] and "DO_NOT_SEND" not in json.dumps(payload)
    assert payload["provider"] == dict(only=["deepinfra"], allow_fallbacks=False)
    assert payload["reasoning"] == dict(enabled=False) and "tools" not in payload
    assert payload["max_tokens"] == flash.OUTPUT
    assert payload["response_format"]["json_schema"]["strict"]
    assert flash.parse(json.dumps(answer()), d) == answer()
    result = flash.expand(answer(), d)
    assert result["value"]["role"] == "other"
    assert result["claims"]["codex"]["mention"] == dict(line=7, quote=d["analysis_lines"][3][1])
    assert [e["line"] for e in claims.inventory(result)["ru"]["evidence"]] == [1, 2]
    # The same evidence anchors can pass structural checks for a bad semantic decision.
    # No rules engine gets to silently change the model's claim.
    assert flash.expand(dict(answer(), role="primary"), d)["value"]["role"] == "primary"
    with pytest.raises(ValueError):
        flash.body(dict(d, dispute="role"))
    for data in [
        dict(answer(), purpose=[0]),
        dict(answer(), ru="English only"),
        dict(answer(), basis=[True]),
        dict(answer(), codex=[]),
        dict(answer(), together=900),
        dict(answer(), codex=[dict(relation="support", ref=4)]),
        dict(answer(), codex=[dict(relation="mention", ref=2)]),
        dict(answer(), tasks=[]),
        dict(answer(), en="<script>"),
    ]:
        with pytest.raises(ValueError):
            flash.parse(json.dumps(data), d)
    for text in ['{"purpose":', '{"purpose":[1],' + json.dumps(answer())[1:]]:
        with pytest.raises(ValueError):
            flash.parse(text, d)
    assert not d["analysis_partial"]
    long = flash.prepare(
        d,
        [[n, "Section " + str(n) + "x" * 100] for n in range(1, 201)]
        + [[205, "Use Codex for review."]],
        len,
    )
    assert long["analysis_partial"] and long["analysis_lines"][-1][0] == 205
    assert d["lines"] == long["lines"]
    config = dict(FLASH, dimensions=4096)
    assert registry.job_key(1, long, "embedding", config) == registry.job_key(
        1, d, "embedding", dict(CONFIG, dimensions=4096)
    )
    assert registry.job_key(1, long, "analysis", config) != registry.job_key(
        1, d, "analysis", config
    )


def test_api_queue_and_durable_claims(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    docs = {i: doc(i) for i in range(1, 5)}
    rows = {i: sample(i) for i in docs}
    rows[2].update(language="Rust", stars=1000)
    cfg = dict(
        FLASH,
        dimensions=2,
        decision=flash.VERSION,
        schema=flash.VERSION,
        binding=flash_gate.binding(),
        partial=True,
        **flash_gate.LIMITS,
    )
    db = connect(tmp_path / "store.db")
    with db:
        observe(db, rows.values())
    assert queue(db, docs, cfg) == 8
    for i, vector in enumerate(([1, 0], [0.8, 0.6], [0.96, 0.28]), 1):
        registry.record(db, i, docs[i], "analysis", cfg, answer())
        registry.record(db, i, docs[i], "embedding", cfg, vector)
    cfg["audits"] = {
        "1": note(docs[1]),
        "2": note(docs[2], ("role", "codex.mention", "tasks.1")),
        "3": note(docs[3]),
    }
    assert queue(db, docs, cfg) == 2
    assert not db.execute("select 1 from operation_queue where operation='decision'").fetchone()
    assert queue(db, {1: dict(docs[1], commit="c" * 40)}, cfg) == 0
    assert (
        queue(
            db,
            {4: docs[4]},
            dict(cfg, blocked={registry.job_key(4, docs[4], "analysis", cfg): "invalid"}),
        )
        == 2
    )
    assert queue(db, {4: docs[4]}, cfg) == 2
    assert db.execute(
        "select state from operation_queue where id=4 and operation='analysis'"
    ).fetchone() == ("failed",)
    original = registry.projected(db, 1, docs[1], cfg)
    assert original["extra"]["analysisStatus"] == "ok"
    with pytest.raises(ValueError):
        registry.projected(db, 1, dict(docs[1], analysis_lines=[[9, "replacement"]]), cfg)
    selection = dict(
        a=[1, 3, 4], b=[1, 2, 4], reasons={i: "fixture" for i in rows}, summary=dict(gaps=[])
    )
    monkeypatch.setattr(router, "perform", lambda *a: pytest.fail("provider"))
    rev = publish(
        tmp_path, db, selection, rows, docs, dict(rules="r11.4", method="router", dense=cfg)
    )
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(tmp_path / "public/preview.json"))
    assert project(rev, 1)["focus"]["role"] == "other"
    other = project(rev, 2)["focus"]
    assert other["role"] == "disputed" and "codex" not in other["tools"]
    assert not other["interactions"] and other["tasks"] == {"notes": 1}
    rates = report(rev)["summary"]["statistics"]["all"]["extended"]
    assert rates["analyzed"] == 2 and rates["disputed"] == rates["missing"] == 1
    assert intersections(rev, "notes", "semantic", "all", 0)["total"] == 2

    def search(group="all", language="", **kw):
        return projects(rev, group, "", "", None, "", 0, language, 9999, **kw)

    result = search(similarTo=1)
    assert [x["id"] for x in result["items"]] == [3, 2]
    assert result["items"][0]["score"] == 0.96
    assert search("a", similarTo=1)["total"] == search(language="Rust", similarTo=1)["total"] == 1
    assert search(indexed=True)["total"] == 3
    with pytest.raises(APIError):
        search("a", similarTo=2)
    assert "embedding" not in json.dumps(result) and "similar" not in json.dumps(result)
    cfg["audits"]["1"]["fields"]["ru"]["reason"] = "tampered"
    with pytest.raises(ValueError):
        registry.projected(db, 1, docs[1], cfg)
    db.close()


def test_remaining_includes_reservations(tmp_path):
    p = SimpleNamespace(path=tmp_path / "money", stage="pilot")
    with sqlite3.connect(p.path) as money:
        router.reserve(money, "old", "pilot", 99_999_998, FLASH)
        with pytest.raises(RuntimeError):
            router.reserve(money, "new", "pilot", 3, FLASH)
    new = dict(analysis=dict(job="new", maximum=2))
    report = flash_run.remaining(p, {"batch": [new, new]})
    assert report["maximum"] == 2 and report["headroom"] == 0
    with pytest.raises(ValueError, match="unfunded by 1"):
        flash_run.remaining(p, {"batch": [new]}, 1)
    with pytest.raises(ValueError, match="pilot prerequisites"):
        from unittest.mock import patch

        with (
            patch.object(flash_gate, "Policy"),
            patch.object(flash_gate, "measure", return_value=dict(checks=dict(grounding=False))),
        ):
            flash_gate.draw(tmp_path)
    assert not (tmp_path / "flash-panel.json").exists()


def test_offline_settlement_recovery_and_stale_answers(tmp_path):
    cfg = dict(FLASH, dimensions=2)
    d = doc()
    db = connect(tmp_path / "store.db")
    with db:
        observe(db, [sample(1)])
    with sqlite3.connect(tmp_path / "money") as m:
        job = registry.job_key(1, d, "analysis", cfg)
        router.reserve(m, job, "pilot", 100, FLASH)
        with pytest.raises(RuntimeError, match="review previous"):
            registry.recover(db, m, 1, d, "analysis", cfg)
        m.execute("create table usage(job,repo,operation,model)")
        m.execute("insert into usage values(?,1,'analysis',?)", (job, FLASH["analysis"]))
        m.execute("update charges set cost=12,status='ok',value=?", (json.dumps(answer()),))
        assert registry.recover(db, m, 1, d, "analysis", cfg)
        assert registry.lookup(db, 1, d, "analysis", cfg)[0] == answer()
        shifted = flash.prepare(d, [[n + 1, s] for n, s in d["analysis_lines"]], len)
        assert registry.job_key(1, shifted, "analysis", cfg) == job
        assert (
            flash.expand(registry.lookup(db, 1, shifted, "analysis", cfg)[0], shifted)["value"][
                "purpose"
            ]["line"]
            == 2
        )
        with pytest.raises(ValueError, match="unbound"):
            claims.checked(flash.expand(answer(), shifted), note(d))
        m.execute("update usage set repo=2")
        with pytest.raises(ValueError, match="unverified"):
            registry.recover(db, m, 1, d, "analysis", cfg)
        assert m.execute("select count(*),sum(cost) from charges").fetchone() == (1, 12)
    db.close()
