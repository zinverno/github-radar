"""Offline R11.9 contracts. Synthetic data only."""

import json
import sqlite3
from unittest.mock import Mock

import pytest
from tools.r11 import cascade, compact, negative, pricing, risk, router, unseen
from tools.r11.publish import key

LINE = "This editor includes an optional AI assistant that summarizes notes."
ANSWER = dict(
    verdict="AI", relation="feature", owner="project", refs=[1], span="optional AI assistant"
)
PACKET = [[1, 900, "# Features", LINE]]
RAW = [[900, LINE]]


def test_independent_question_and_evidence():
    raw = [[1, "# Notes"], [2, "Edit notes on disk."], [899, "# Features"], *RAW]
    d = dict(id=5, commit="a" * 40, blob="b" * 40, full_hash=key(raw))
    row = dict(technical=True, first="other", job="flash", primary="secret-primary")
    spec = negative.request(d, row, raw, [0, []], lambda s: len(s) // 3, "rules")
    body = negative.body(spec["packet"])
    assert "secret-primary" not in json.dumps(body)
    assert body["provider"] == dict(only=["relace"], allow_fallbacks=False)
    assert any(v[1:] == PACKET[0][1:] for v in spec["packet"])
    for changed in ("primary", "unknown", "error"):
        with pytest.raises(ValueError):
            negative.request(d, dict(row, first=changed), raw, [0, []], len, "rules")
    with pytest.raises(ValueError):
        negative.request(d, row, RAW, [0, []], len, "rules")
    assert negative.parse(json.dumps(ANSWER), PACKET, RAW) == ANSWER
    assert negative.final("other", "ok", ANSWER) == "ai"
    for status in ("invalid", "uncertain", "pending", "rate-limit", "http-error"):
        assert negative.final("other", status, None) == "other"
    for verdict in ("Non-AI", "unknown"):
        assert negative.final("other", "ok", dict(verdict=verdict)) == "other"
    with pytest.raises(ValueError):
        negative.final("primary", "ok", ANSWER)
    with pytest.raises(ValueError):
        negative.parse(json.dumps(ANSWER), PACKET, [[900, "substitution"]])


@pytest.mark.parametrize(
    "bad",
    [
        dict(refs=[True]),
        dict(refs=[900]),
        dict(refs=[1, 1]),
        dict(span="invented phrase"),
        dict(relation="development"),
        dict(owner="other"),
    ],
)
def test_bad_pro_claim(bad):
    with pytest.raises(ValueError):
        negative.parse(json.dumps(dict(ANSWER, **bad)), PACKET, RAW)


def test_quota_and_ceiling():
    pool = {str(i): 90 for i in reversed(range(150))}
    assert risk.select(pool, 150, 20) == list(map(str, range(20)))
    assert len(risk.select({str(i): 60 for i in range(141)}, 141, 20)) == 18
    assert risk.select({"2": risk.THRESHOLD - 1}, 150, 20) == []
    for q in (0, 21):
        with pytest.raises(ValueError):
            risk.select(pool, 150, q)
    assert negative.maximum() == 200595
    with pytest.raises(ValueError):
        negative.maximum(1771)
    plan = {str(i): dict(jobs=dict(analysis={"maximum": 10000})) for i in range(5241)}
    control = {k: plan[k] for k in list(plan)[:150]}
    b = cascade.budget(plan, control, dict(pilot=0, total=0))
    assert b["proInitial"] == 678 and b["project"] == 52410000 + 698 * 200595
    assert cascade.blocks(plan, control) == cascade.blocks(dict(reversed(plan.items())), control)
    with pytest.raises(ValueError):
        cascade.budget(plan, control, dict(pilot=148500000, total=0))


def test_block_authority_and_disabled_legacy_pro(tmp_path, monkeypatch):
    cfg = pricing.PRO
    frozen = dict(
        blocks=dict(pilot=[list(map(str, range(150)))], initial=[]),
        quota=1,
        pro=cfg,
        operation=negative.VERSION,
    )
    unseen.lock(tmp_path, "r119-freeze", frozen)
    spec = dict(packet=PACKET, tokens=257, maximum=negative.maximum(257), job="bound")
    group = dict(
        ids=frozen["blocks"]["pilot"][0],
        registration=key(frozen),
        phase="pilot",
        jobs={"5": key(spec)},
    )
    unseen.lock(tmp_path, "block", group)

    def initialize(self, *a, **kw):
        import threading

        self.lock = threading.Lock()
        self.cfg = cfg
        self.path = tmp_path
        self.count = {"analysis": lambda s: 1}
        self.approved = {"bound"}

    monkeypatch.setattr(pricing.Policy, "__init__", initialize)
    policy = compact.Compact(tmp_path, "pilot", key(frozen), "block", {"5": spec})
    policy.refresh = Mock()
    body = policy.authorize_review(5, spec)
    with pytest.raises(ValueError):
        policy.authorize(tmp_path, "bound", "analysis", body, "pilot", cfg)
    with pytest.raises(ValueError):
        pricing.quote("analysis", body, len, [85, 310])
    for i, change in ((4, {}), (5, {"job": "another"}), (5, {"maximum": 0}), (5, {"packet": []})):
        with pytest.raises(ValueError):
            policy.authorize_review(i, dict(spec, **change))
    policy.registration = "wrong"
    with pytest.raises(ValueError):
        policy.authorize_review(5, spec)
    with pytest.raises(ValueError):
        cascade.require({"passed": False, "registration": key(frozen)}, frozen, "no")


def test_receipt_recovery_without_repost(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.execute(
        "create table usage(job primary key,operation,repo,model,provider,input,output,reason)"
    )
    spec = dict(job="x", packet=PACKET, tokens=1000, maximum=negative.maximum(1000))
    reply = dict(
        model=pricing.PRO["analysis"],
        provider="Relace",
        choices=[dict(finish_reason="stop", message={"content": json.dumps(ANSWER)})],
        usage=dict(cost=0.01, prompt_tokens=800, completion_tokens=50),
    )
    send = Mock(return_value=Mock(status_code=200, json=lambda: reply))
    monkeypatch.setattr(compact.httpx, "post", send)
    assert router.reserve(db, "x", "pilot", spec["maximum"], pricing.PRO) is None
    with pytest.raises(RuntimeError):
        router.reserve(db, "x", "pilot", spec["maximum"], pricing.PRO)
    compact.settle(db, "x", 5, spec, RAW, {}, "dummy")
    assert compact.cached(db, 5, "pilot", spec, "", RAW)["result"] == ANSWER
    assert router.reserve(db, "x", "pilot", spec["maximum"], pricing.PRO) == ANSWER
    assert send.call_count == 1
    db.execute("update usage set repo=42")
    with pytest.raises(ValueError):
        compact.cached(db, 5, "pilot", spec, "", RAW)
    db.close()
