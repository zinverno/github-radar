"""Regression controls do not read credentials or make external calls."""

import json
import sqlite3
from types import SimpleNamespace

import pytest
from tools.r11 import decisions, quality, review, router, variants
from tools.r11.plan import binding
from tools.r11.pricing import CONFIG
from tools.r11.publish import key
from tools.r11.registry import job_key
from tools.r11.test_dense import fixture


def response(**extra):
    return json.dumps(
        dict(
            dict(
                en="Edit notes",
                ru="Редактор заметок",
                product="editor",
                purpose=1,
                evidence=1,
                decision="no_ai_claim",
                rationale="An editor",
                tasks=[],
                directions=[],
                technology=[],
                link=0,
                claude="absent",
                codex="absent",
            ),
            **extra,
        )
    )


def test_isolated_invalid_relation_and_omitted_feature():
    lines = [[1, "Local editor. Contributors use Codex."]]
    data = response(codex="support:1")
    with pytest.raises(ValueError):
        router.expand(data, lines)
    a = router.expand(data, lines, isolate=True)
    assert a["role"] == "other" and a["codex"]["label"] == "insufficient"
    raw = lines + [[105, "可选的手写识别和训练功能。"]]
    assert "unexplained_feature" in decisions.reasons(raw, a)
    assert raw[1] in decisions.context(raw, lines, len)
    assert decisions.resolve(a, raw)[0]["codex"]["label"] == "mention"
    with pytest.raises(ValueError):
        router.expand(response(purpose=7, codex="support:1"), lines, isolate=True)


def test_separate_tool_claims_include_late_mentions_and_table_context():
    lines = [[i, "Codex"] for i in range(1, 8)]
    lines.extend(
        [
            [9, "# Benchmark"],
            [10, "Comparing Claude Code and Codex."],
            [11, "# Client support"],
            [12, "| Tool | Supported |"],
            [13, "| Codex | ✅ |"],
            [14, "# Contributors"],
            [15, "Install Claude Code."],
        ]
    )
    r = decisions.tools(lines)
    assert r["codex"]["label"] == "support"
    assert r["codex"]["evidence"]["line"] == 13
    assert r["codex"]["claims"]["comparison"]["line"] == 10
    assert r["claude"]["label"] == "comparison" and "mention" in r["claude"]["claims"]
    assert decisions.tools([[1, "Install the Claude Code plugin"]])["claude"]["label"] == "support"
    assert decisions.tools([[1, "We do not support Codex"]])["codex"]["label"] == "mention"


@pytest.mark.parametrize(
    "line",
    [
        "pkg/README.md",
        "Coming soon.",
        "# My Project",
        "This repository has been cleared due to copyright reasons.",
        "[Index](#index)",
    ],
)
def test_no_fabricated_purpose(line):
    a = router.expand(response(), fixture(1)["lines"])
    assert decisions.reasons([[1, line]], a) == ["no_purpose"]
    value, _ = decisions.resolve(a, [[1, line]])
    assert value["role"] == "unknown" and not value["en"]


def test_separate_job_keys_and_evidence():
    d = fixture(1)
    cfg = dict(CONFIG, dimensions=4096, decision=decisions.version())
    assert binding() == "cdd37ade54c2432d9d9a1ca938ec26fb7254328106bd1839edf16689dd9edcb3"
    new = dict(cfg, decision="experimental")
    assert review.decision_key(1, d, new) != review.decision_key(1, d, cfg)
    for op in ("analysis", "embedding"):
        assert job_key(1, d, op, cfg) == job_key(1, dict(d, stars=900), op, new)
    doc = review.question(d, d["lines"], len, "role")
    assert job_key(1, d, "analysis", cfg) != job_key(1, doc, "analysis", cfg)
    with pytest.raises(ValueError, match="unverified"):
        decisions.parse(json.dumps(dict(purpose=1, feature=98, relation="extra", reason="AI")), doc)


def test_positions_verify_both_receipts_and_versions(tmp_path, monkeypatch):
    policy = SimpleNamespace(path=tmp_path / "money")
    job = dict(case=2, pos=0, job="example", tokens=1, maximum=1)
    doc = fixture(1)
    a = router.expand(response(), doc["lines"])
    with sqlite3.connect(policy.path) as db:
        db.execute("create table charges(job,status,cost,value,stamp)")
        db.execute("insert into charges values('example','ok',1,?,'now')", (json.dumps(a),))
    monkeypatch.setattr(variants, "inputs", lambda *_: ([job], [doc]))
    panel = dict(
        manifest=key([[job], binding()]),
        cases=[dict(job, role="other", claude="absent", codex="absent")],
    )
    assert quality.position_checks(panel, panel, policy)["correct"] == 1
    for tampered in [
        dict(panel, manifest="other"),
        dict(panel, cases=[dict(panel["cases"][0], codex="support")]),
    ]:
        with pytest.raises(ValueError):
            quality.position_checks(panel, tampered, policy)


def test_question_schema_cannot_choose_zero_and_old_attempt_is_distinct():
    d = fixture(1)
    cfg = dict(CONFIG, dimensions=4096)
    v1 = review.question(d, d["lines"], len, "role", "question-1")
    v2 = review.question(d, d["lines"], len, "role")
    assert job_key(1, v1, "analysis", cfg) != job_key(1, v2, "analysis", cfg)
    body = router.payload(cfg, v2, "analysis")
    props = body["response_format"]["json_schema"]["schema"]["properties"]
    assert props["purpose"]["enum"] == props["feature"]["enum"] == [1, 2, 3]
    assert "feature 0" not in body["messages"][0]["content"]
    with pytest.raises(ValueError, match="unverified"):
        decisions.parse(
            json.dumps(dict(purpose=0, feature=0, relation="unclear", reason="No purpose")), v2
        )


def test_disputed_queue_resumes_and_preserves_vector(tmp_path):
    from tools.r11.cohorts import connect, observe
    from tools.r11.registry import projected, record
    from tools.r11.test_catalog import sample
    from tools.r11.worker import queue

    db = connect(tmp_path / "store.db")
    d = fixture(1)
    cfg = dict(
        CONFIG,
        dimensions=2,
        decision=decisions.version(),
        policy=SimpleNamespace(count={"analysis": len}),
    )
    with db:
        observe(db, [sample(1)])
    (tmp_path / "pinned").mkdir()
    (tmp_path / "pinned/1.json").write_text(json.dumps(d))
    a = router.expand(response(), d["lines"])
    record(db, 1, d, "analysis", cfg, a)
    record(db, 1, d, "embedding", cfg, [1, 0])
    assert queue(db, {1: d}, cfg) == 1
    assert projected(db, 1, d, cfg)["role"] == "pending"
    money = sqlite3.connect(":memory:")
    money.execute("create table charges(job,status,cost,value,stamp)")
    money.execute(
        "insert into charges values(?,'ok',1,?,'now')",
        (job_key(1, d, "analysis", cfg), json.dumps(a)),
    )
    result = review.resolve(db, money, tmp_path, d, cfg, store=True)
    assert result == review.resolve(db, money, tmp_path, d, cfg, store=True)
    assert queue(db, {1: dict(d, stars=3)}, cfg) == 0
    assert projected(db, 1, d, cfg)["role"] == "other"
    money.execute("update charges set value='{}'")
    with pytest.raises(ValueError, match="mismatch"):
        review.resolve(db, money, tmp_path, d, cfg)
    with pytest.raises(ValueError, match="stale"):
        review.final(db, 1, d, dict(cfg, decision="wrong"))


def test_exact_source_exclusion_and_reordered_title():
    from tools.r11.unseen import fingerprints

    before = [[1, "# Project"], [2, "**Templates** for bots."]]
    moved = [[8, "# Fork"], [9, "Templates for bots!"]]
    assert fingerprints(before) & fingerprints(moved)
    assert not fingerprints(before) & fingerprints([[1, "Tool for backup."]])


def test_tool_claims_have_distinct_anchors():
    # Minimal paraphrases. Never store provider outputs or private source in fixtures.
    lines = [
        [12, "Install a plugin for Claude Code."],
        [21, "Benchmark comparison of Claude Code and Codex."],
    ]
    claims = decisions.tools(lines)
    assert claims["claude"]["claims"]["support"]["line"] == 12
    assert claims["claude"]["claims"]["comparison"]["line"] == 21
    assert set(claims["codex"]["claims"]) == {"comparison"}
    assert (
        decisions.tools([[1, "Works with Claude Code and Codex."]])["codex"]["label"] == "support"
    )


def test_grounding_cannot_be_a_flag_or_reused_across_decisions(tmp_path):
    freeze = {"at": "2026-01-01"}
    path = tmp_path / "evidence-review.json"
    assert quality.grounded(tmp_path, {"1": {}}, freeze) == (False, None)
    entry = {"note": "No support in title", "proof": {"decision": "first"}, "rejections": ["role"]}
    data = dict(at="2026-01-02", reviewer="test", freeze=key(freeze), cases={"1": entry})
    path.write_text(json.dumps(data))
    assert not quality.grounded(tmp_path, {"1": entry["proof"]}, freeze)[0]
    with pytest.raises(ValueError, match="unbound"):
        quality.grounded(tmp_path, {"1": {"decision": "second"}}, freeze)
