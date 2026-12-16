"""No provider, private data, or model downloads."""

import json
from types import SimpleNamespace

import pytest
from tools.r11 import assessment, claims, flash, flash_gate, registry, role, study
from tools.r11.cohorts import connect, observe
from tools.r11.passages import windows
from tools.r11.pricing import REVISED
from tools.r11.publish import publish
from tools.r11.test_catalog import sample
from tools.r11.test_flash import answer, doc

from github_radar.api.routes import catalog
from github_radar.local_search import MODEL


def test_compact_only_and_independent_fields():
    d = doc()
    first = answer()
    assert role.question(d, d["analysis_lines"], first, len)
    assert not role.difficult(first, [d["analysis_lines"][0], d["analysis_lines"][-1]], {})
    first["role"] = "auxiliary"
    q = role.question(d, d["analysis_lines"], first, len)
    body = role.body(q)
    assert body["model"] == REVISED["analysis"] and not body["provider"]["allow_fallbacks"]
    assert body["max_tokens"] == 110 and "tools" not in body
    assert "A notebook." not in body["messages"][1]["content"]
    reply = dict(purpose=1, basis=1, decision="other_external")
    raw = flash.expand(first, d)
    entry = role.apply(raw, q, role.parse(json.dumps(reply), q))
    assert entry["value"]["role"] == "other" and raw["value"]["role"] == "auxiliary"
    for field in ("ru", "en", "technology", "tasks", "codex"):
        assert entry["value"][field] == raw["value"][field]
    for v in [dict(reply, basis=99), dict(reply, en="inject"), dict(reply, purpose=True)]:
        with pytest.raises(ValueError):
            role.parse(json.dumps(v), q)
    with pytest.raises(ValueError):
        role.parse('{"basis":1,"basis":2,"decision":"other_external","purpose":1}', q)
    with pytest.raises(ValueError):
        role.body(dict(q, lines=[[1, "replaced"]]))
    row = assessment.project(entry, first, "proof", "job", {"ru": "bad number"})
    visible = study.reviewed(row, None)
    assert "en" in visible and "role" in visible and "ru" not in visible
    row["visibility"]["automatic"].append("ru")
    with pytest.raises(ValueError):
        study.reviewed(row, None)
    row = assessment.project(entry, first, "proof", "job", {"role": "invalid extra response"})
    masked, _ = claims.redact(entry, study.reviewed(row, None))
    assert masked["role"] == "disputed" and masked["en"] == "A notebook."


def test_new_without_individual_audit(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    db = connect(tmp_path / "store.db")
    docs = {i: doc(i) for i in [1, 2]}
    rows = {i: sample(i) for i in docs}
    with db:
        observe(db, rows.values())
    cfg = dict(
        REVISED,
        dimensions=2,
        partial=True,
        **flash_gate.LIMITS,
        arbitrations={},
        reviewedBy=role.VERSION,
        audits={},
    )
    first = flash.parse(json.dumps(answer()), docs[1])
    registry.record(db, 1, docs[1], "analysis", cfg, first)
    registry.record(db, 1, docs[1], "embedding", cfg, [1.0, 0.0])
    pending = registry.projected(db, 1, docs[1], cfg)
    assert pending["role"] == "disputed" and pending["extra"]["descriptions"][1] == first["en"]
    q = role.question(docs[1], docs[1]["analysis_lines"], first, len)
    entry = role.apply(
        flash.expand(first, docs[1]), q, dict(purpose=1, basis=2, decision="auxiliary_optional")
    )
    cfg["arbitrations"]["1"] = assessment.project(
        entry, first, "proof", registry.job_key(1, docs[1], "analysis", cfg), {}
    )
    rev = publish(
        tmp_path,
        db,
        dict(a=[1], b=[1, 2], reasons={1: "a", 2: "b"}, summary=dict(gaps=[])),
        rows,
        docs,
        dict(rules="r11.6", method="router", dense=cfg),
    )
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(tmp_path / "public/preview.json"))
    result = catalog.projects(
        rev, "all", "", "", None, "", 0, "", 100, origin="automatic", role="auxiliary"
    )
    assert result["total"] == 1 and result["items"][0]["descriptions"] == [first["ru"], first["en"]]
    detail = catalog.project(rev, 1)["focus"]
    assert detail["indexed"] and detail["basis"]["purpose"]["line"] == 1
    assert detail["verifiedFields"] == [] and "role" in detail["automaticFields"]
    assert not catalog.intersections(rev, "semantic", "notes", "all", 0)["total"]
    report = catalog.report(rev, True)
    fields = report["summary"]["statistics"]["all"]["extended"]
    assert fields["automaticFields"]["role"] == 1 and fields["missing"] == 1
    assert next(r for r in report["members"] if r["id"] == 1)["roleOrigin"] == "automatic"
    db.close()


def test_full_tail_and_project_pooling(tmp_path, monkeypatch):
    from github_radar import passages

    np = pytest.importorskip("numpy")

    class Tokenizer:
        def encode_batch(self, lines, **kwargs):
            return [SimpleNamespace(ids=list(range(len(s)))) for s in lines]

        def encode(self, text, **kwargs):
            return SimpleNamespace(ids=[0])

    tok = Tokenizer()
    segments = list(windows([[1, "Intro"], [5, "# Feature"], [6, "x" * 240]], tok))
    assert [n for n, _ in segments] == [1, 5, 6, 6, 6]
    assert sum(len(v) for _, v in segments) == 254
    rows = np.zeros(3, dtype=[("id", "<i8"), ("line", "<i4"), ("v", "i1", (256,))])
    rows["id"] = [1, 1, 2]
    rows["line"] = [1, 2000, 3]
    rows["v"][:, :2] = [[0, 1], [1, 0], [1, 1]]
    monkeypatch.setattr(passages, "model", lambda folder: (tok, np.eye(256, dtype=np.float32)))
    monkeypatch.setattr(passages, "load", lambda folder, digest: rows)
    with pytest.raises(ValueError):
        passages.rank(tmp_path, "d", [2, 1], "test")
    monkeypatch.setenv("RADAR_LOCAL_SEARCH", str(tmp_path))
    monkeypatch.setattr(catalog, "local_scores", lambda *a, **kw: {1: 0.0, 2: 0.1})
    data = dict(
        summary=dict(
            textModel=MODEL, textIndex="test", passages=dict(model=passages.VERSION, digest="d")
        ),
        textIds=[1, 2],
    )
    lines = {}
    scores = catalog.semantic_scores(data, "test", lines)
    assert len(scores) == 2 and scores[1] > scores[2] and lines == {1: 2000, 2: 3}


def test_stale_review_and_repeated_primary():
    from tools.r11 import router
    from tools.r11.pricing import PRO, Policy
    from tools.r11.publish import key

    d = doc()
    first = answer()
    entry = flash.expand(first, d)
    row = assessment.project(entry, first, "settled", "analysis", {})
    digest = claims.evidence(entry)
    visible = study.reviewed(row, None)
    record = dict(
        at="today",
        operation="settled",
        reviewer="test",
        proof=digest,
        fields={name: dict(verdict="supported", reason="test") for name in digest["fields"]},
        published=key(claims.redact(entry, visible)),
    )
    record["digest"] = key(record)
    data = {"control": {"1": row}}
    assessment.inspect_fields(data, {"1": record})
    for field in ("digest", "operation", "published", "proof"):
        with pytest.raises(ValueError):
            assessment.inspect_fields(data, {"1": dict(record, **{field: "corrupted"})})
    q = role.question(d, d["analysis_lines"], first, len)
    assert registry.job_key(1, q, "analysis", REVISED) != registry.job_key(
        1, d, "analysis", REVISED
    )
    for op in ("analysis", "embedding"):
        cfg = dict(REVISED, dimensions=4096)
        assert registry.job_key(1, d, op, cfg) == registry.job_key(
            1, dict(d, stars=9000), op, dict(cfg, reviewedBy=role.VERSION)
        )
    p = object.__new__(Policy)
    p.path, p.approved, p.stage, p.cfg = "db", {"job"}, "initial", PRO
    with pytest.raises(ValueError, match="unauthorized"):
        p.authorize("db", "job", "analysis", {}, "initial", PRO)
    assert router.payload(REVISED, q, "analysis") == role.body(q)


def test_refuse_initial_without_gate(monkeypatch, tmp_path):
    from tools.r11 import quality

    monkeypatch.setattr(quality, "measure", lambda root: dict(passed=False))
    with pytest.raises(ValueError, match="failed or changed"):
        assessment.initial(tmp_path, tmp_path / "replacement", "x")
