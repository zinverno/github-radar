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
