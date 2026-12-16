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
    policy.stage = "initial"
    with pytest.raises(ValueError):
        policy.authorize_review(5, spec)
    policy.stage = "pilot"
    enlarged = {"5": spec, "6": dict(spec, job="second")}
    unseen.lock(tmp_path, "over", dict(group, jobs={i: key(x) for i, x in enlarged.items()}))
    with pytest.raises(ValueError):
        compact.Compact(tmp_path, "pilot", key(frozen), "over", enlarged).authorize_review(5, spec)
    policy.registration = "wrong"
    with pytest.raises(ValueError):
        policy.authorize_review(5, spec)
    with pytest.raises(ValueError):
        cascade.require({"passed": False, "registration": key(frozen)}, frozen, "no")


def test_compact_route_price_and_shared_limits():
    endpoint = dict(
        tag="relace",
        status=0,
        supported_parameters=["response_format", "max_tokens", "temperature", "reasoning"],
        variable_pricings=[],
        pricing_units=dict.fromkeys(["prompt", "completion", "input_cache_read"], "token"),
        pricing=dict(prompt="0.000085", completion="0.000310", input_cache_read="0"),
        context_length=32000,
        max_completion_tokens=4096,
    )
    raw = dict(id=pricing.PRO["analysis"], endpoints=[endpoint])
    assert pricing.rates("analysis", pricing.PRO, raw) == endpoint["pricing"]
    endpoint["pricing"]["completion"] = "0.000311"
    with pytest.raises(ValueError, match="tariff"):
        pricing.rates("analysis", pricing.PRO, raw)
    endpoint["tag"] = "fallback"
    with pytest.raises(ValueError, match="route"):
        pricing.rates("analysis", pricing.PRO, raw)
    db = sqlite3.connect(":memory:")
    assert router.reserve(db, "flash", "pilot", 149_900_000, pricing.PRO) is None
    with pytest.raises(RuntimeError):
        router.reserve(db, "compact", "pilot", negative.maximum(), pricing.PRO)
    assert db.execute("select count(*) from charges").fetchone() == (1,)
    db.close()


def test_publication_veto_never_replaces_a_prediction():
    from tools.r11 import cascade_stage

    labels = [dict(id=1, role="other"), dict(id=2, role="primary"), dict(id=3, role="unknown")]
    decisions = {"1": dict(final="ai"), "2": dict(final="other"), "3": dict(final="other")}
    gate = dict(answers=key(decisions))
    assert cascade_stage.objections(labels, decisions, gate) == {"1", "2"}
    row = dict(classification="disputed", role="disputed", analysisStatus="disputed")
    d = dict(decisions["1"], review=dict(status="ok", result=ANSWER), source="pro")
    cascade_stage.overlay(row, d, withheld=True)
    assert row["classification"] == "disputed" and "binaryReview" not in row
    with pytest.raises(ValueError):
        cascade_stage.overlay(dict(row, basis=dict(ai=ANSWER)), d, withheld=True)
    decisions["2"]["final"] = "primary"
    with pytest.raises(ValueError):
        cascade_stage.objections(labels, decisions, gate)


def test_withdrawal_refills_only_from_existing_eligible_top(tmp_path):
    from tools.r11 import cascade_stage

    for folder in ("replacement/public", "state/public", "rank"):
        (tmp_path / folder).mkdir(parents=True)
    rows = [
        dict(
            id=i,
            name=f"org/p{i}",
            stars=10 + i,
            language="Go",
            tags=[],
            created="2025-01-01",
            pushed="2026-04-30",
            archived=False,
        )
        for i in [1, 2, 3, 4]
    ]
    initial = dict(a=[1, 2], b=[2, 3], reasons={"2": "core", "3": "core"})
    unseen.lock(tmp_path, "replacement/selection", initial)
    unseen.lock(tmp_path, "replacement/union", rows[:3])
    unseen.lock(tmp_path, "rank/top", dict(size=2, end="2026-12-01", rows=rows))
    unseen.lock(tmp_path, "state/public/revoked", [3])
    unseen.lock(tmp_path, "replacement/public/revoked", [])
    selected, records, docs = cascade_stage.membership(tmp_path, {})
    assert selected["a"] == [1, 2] and selected["b"] == [2, 1]
    assert selected["reasons"][1].startswith("withdrawal/")
    assert selected["reasons"][3] == "withdrawn"
    assert selected["summary"] == dict(both=2, union=2, withdrawnSinceFreeze=1)
    assert set(records) == set(docs) == {1, 2}
    assert unseen.read(tmp_path, "replacement/selection") == initial
    with pytest.raises(ValueError, match="enrollment"):
        with cascade_stage.receipts_at_enrollment(tmp_path, None):
            pytest.fail("unknown enrollment")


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


def test_binary_only_card_round_trip(tmp_path, monkeypatch):
    from tools.r11 import cascade_stage, publish
    from tools.r11.test_catalog import sample

    from github_radar.api.routes import catalog

    row = dict(
        sample(22),
        a=1,
        b=1,
        classification="disputed",
        role="disputed",
        basis={},
        feature=None,
        tasks={},
        tools={},
        technologies=["SQLite"],
        tagAI=False,
        disputedFields=["role", "rationale"],
        automaticFields=["technology.0"],
        verifiedFields=[],
        vector=True,
        status="author",
        analysisStatus="disputed",
        area="notes",
        cluster=None,
        similar=[],
        pairs=[],
        automaticPairs=[],
        intro="editor",
        technical=True,
        descriptions=["Блокнот", "Notes"],
    )
    proof = dict(
        first="other",
        source="pro",
        final="ai",
        review=dict(status="ok", result=ANSWER),
        request=dict(packet=PACKET),
    )
    cascade_stage.overlay(row, proof)
    assert row["basis"] == {"ai": dict(line=900, quote=ANSWER["span"])}
    assert row["role"] == "ai-only" and row["roleOrigin"] == "automatic"
    assert row["feature"] is None and "role" not in row["automaticFields"]
    group = cascade_stage.statistics([row])
    for g in group.values():
        assert g["binary"]["ai"] == g["extended"]["aiOnly"] == 1
        assert g["extended"]["primary"] == g["extended"]["auxiliary"] == 0
    rev = "d" * 64
    page = dict(positions={}, pairs=[], automaticPairs=[])
    data = dict(
        summary=dict(preview=True, statistics=group),
        version=rev,
        records=[row],
        titles={},
        details={"22": dict(path="README.md")},
        pages={"all": page},
    )
    unseen.lock(tmp_path, "revoked", [])
    publish.switch(tmp_path, data, set())
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(tmp_path / "preview.json"))
    assert catalog.overview("all", "ai")["filtered"] == 1
    assert catalog.project(rev, 22, classification="ai")["focus"]["basis"] == row["basis"]
    search = catalog.projects(
        rev, "all", "notes", "", None, "", 0, "", 100, classification="ai", role="ai-only"
    )
    assert search["total"] == 1 and search["items"][0]["classificationSource"] == "pro"
    member = catalog.report(rev, True)["members"][0]
    assert member["role"] == "ai-only" and member["binaryReview"] == "AI"
    assert not member.keys() & {"basis", "span", "packet", "request", "lines"}
    with pytest.raises(ValueError):
        cascade_stage.overlay(row, proof)
