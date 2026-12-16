"""Offline primary-only selection, scoring and spending boundaries."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from tools.r11 import assessment, extended, flash, quality, role, study
from tools.r11.pricing import REVISED
from tools.r11.publish import key
from tools.r11.test_flash import answer, doc


def test_primary_has_no_referral_and_keeps_answer(monkeypatch):
    first = dict(answer(), role="auxiliary")
    monkeypatch.setattr(role, "question", Mock(side_effect=AssertionError))
    p = SimpleNamespace(cfg=REVISED)
    row = assessment.resolve(None, None, p, -1, doc(), first, "receipt", primary=True)
    assert row["technical"] and row["role"] == row["first"] == "auxiliary"
    assert row["entry"] == flash.expand(first, doc())
    assert row["primary"] == key(first)
    assert "role" in study.reviewed(row, None)
    failed = assessment.resolve(None, None, p, -1, doc(), None, "receipt", primary=True)
    assert not failed["technical"] and failed["role"] == "error"


def test_single_draw_enriches_long_and_optional():
    pool = [
        (dict(id=i, lang="zh", role="auxiliary" if i < 22 else "unknown"), i < 50, True)
        for i in range(220)
    ]
    strata = extended.select(pool)
    assert len(strata) == len(set(strata)) == 150
    assert sum(x == "prior-auxiliary" for x in strata.values()) == 22
    assert sum(x == "feature-long" for x in strata.values()) == 6
    with pytest.raises(ValueError):
        extended.select([row for row in pool if not row[1]])


@pytest.mark.parametrize(
    "accuracy,macro,passed", [(0.9, True, False), (0.91, False, False), (0.91, True, True)]
)
def test_strict_admission(accuracy, macro, passed):
    data = dict(score=dict(final=dict(accuracy=accuracy)), checks=dict(roles=True, macro=macro))
    assert extended.strict(data)["passed"] is passed


def test_gate_precedes_money_and_cannot_repay_embeddings(tmp_path, monkeypatch):
    policy = SimpleNamespace(cfg=REVISED, stage="initial")
    with pytest.raises(ValueError, match="analysis only"):
        extended._execute(tmp_path, policy, {"1": dict(jobs=dict(embedding={}))})
    monkeypatch.setattr(extended, "_execute", Mock(side_effect=AssertionError))
    (tmp_path / "r117-panel.json").touch()
    monkeypatch.setattr(extended, "measure", lambda root: dict(passed=False))
    with pytest.raises(ValueError, match="quality"):
        extended.initial(tmp_path, key(quality.measure(tmp_path)))
    assert not (tmp_path / "r117-initial.json").exists()


def test_finish_binds_gate_before_dispatch(tmp_path, monkeypatch):
    gate = dict(passed=True, checks={"roles": True})
    monkeypatch.setattr(extended, "measure", lambda root: gate)
    start = Mock()
    monkeypatch.setattr(extended, "initial", start)
    with pytest.raises(ValueError, match="incomplete audit"):
        extended.finish(tmp_path)
    (tmp_path / "r117-notes.json").touch()
    extended.finish(tmp_path)
    start.assert_called_once_with(tmp_path, key(gate))
    gate["passed"] = False
    with pytest.raises(ValueError, match="changed gate"):
        extended.finish(tmp_path)
    start.assert_called_once()


def test_failed_analysis_separate_from_waiting_in_public_views(tmp_path, monkeypatch):
    import hashlib
    import json

    from github_radar.api.routes import catalog

    version = "a" * 64
    rows = [
        dict(
            id=i,
            name=f"x/{i}",
            status="author",
            role="pending",
            analysisStatus=status,
            stars=5,
            b=i,
            a=0,
            area=None,
            intro=None,
            tasks={},
            cluster=0,
            language="Go",
        )
        for i, status in enumerate(
            ("invalid", "rate-limit", "uncertain", "http-error", "pending", "missing"), 1
        )
    ]
    raw = json.dumps(
        dict(version=version, records=rows, pages={}, summary={"preview": True})
    ).encode()
    (tmp_path / (version + ".json")).write_bytes(raw)
    (tmp_path / "revoked.json").write_text("[]")
    pointer = tmp_path / "preview.json"
    pointer.write_text(json.dumps(dict(version=version, sha256=hashlib.sha256(raw).hexdigest())))
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(pointer))

    def query(role):
        return catalog.projects(version, "b", "", "", None, "", 0, "", 100, role=role)["items"]

    assert [r["id"] for r in query("failed")] == [1, 2, 3, 4]
    assert [r["id"] for r in query("pending")] == [5, 6]
    assert query("unknown") == []
    assert [r["role"] for r in catalog.report(version, True)["members"]] == ["failed"] * 4 + [
        "pending"
    ] * 2
