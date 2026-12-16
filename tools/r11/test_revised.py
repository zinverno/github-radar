"""Synthetic tests of the changed publication rules. No provider or private files."""

import json
import sqlite3

import httpx
import pytest
from tools.r11 import claims, flash, flash_gate, referee, registry, router, study
from tools.r11.cohorts import connect, observe
from tools.r11.pricing import PRO, REVISED
from tools.r11.publish import key, publish, save
from tools.r11.test_catalog import sample
from tools.r11.test_flash import answer, doc, note
from tools.r11.vector_batches import allocate, reconcile
from tools.r11.worker import queue

from github_radar.api.errors import APIError
from github_radar.api.routes import catalog
from github_radar.local_search import MODEL


def test_selective_arbitration_only():
    d = doc()
    raw = d["analysis_lines"]
    assert key(raw) == d["full_hash"]
    assert not referee.question(d, answer(), raw)
    first = dict(answer(), role="primary")
    q = referee.question(d, first, raw)
    assert set(q["conflicts"]) == {"role"}
    sent = referee.body(q)
    assert sent["model"] == PRO["analysis"] and not sent["provider"]["allow_fallbacks"]
    obj = json.loads(sent["messages"][1]["content"])
    assert obj["original"] == first and obj["README"][-1][1:] == raw[-1]
    patch = dict(role="other", basis=[1], justification="Standalone notebook.")
    entry, rejected = study.decision(d, raw, first, patch, len)
    assert not rejected and entry["value"]["role"] == "other"
    assert entry["value"]["codex"]["label"] == "mention"
    assert entry["question"] == key(sent)
    entry, unresolved = study.decision(d, raw, first, None, len)
    assert entry["value"]["role"] == "primary" and "role" in unresolved
    for changed in [dict(patch, ru="Лишнее"), dict(patch, basis=[20])]:
        with pytest.raises(ValueError):
            referee.apply(q, changed)
    with pytest.raises(ValueError):
        referee.apply(dict(q, sent=[2, 3, 4]), patch)
    with pytest.raises(ValueError):
        referee.question(d, first, raw[:-1])
    with pytest.raises(ValueError):
        referee.parse('{"role":"other","role":"primary"}', q)


def test_separate_fields_and_admission():
    d = doc()
    entry = flash.expand(answer(), d)
    row = dict(entry=entry, proof="a", unresolved={"codex": "conflict"})
    record = note(d, ["ru", "tasks.0"])
    record.pop("digest")
    record.update(operation="a")
    record["digest"] = key(record)
    accepted = study.reviewed(row, record)
    card, _ = claims.redact(entry, accepted)
    assert not card["ru"] and card["en"] == "A notebook."
    assert card["role"] == "other" and card["codex"]["label"] == "insufficient"
    assert not card["interactions"] and card["tasks"][0]["label"] == "semantic"
    with pytest.raises(ValueError):
        study.reviewed(dict(row, proof="b"), record)
    entry["value"]["role"] = "auxiliary"
    with pytest.raises(ValueError):
        study.reviewed(row, record)
    refs = [dict(id=i, role=k) for i, k in enumerate(("primary", "other", "auxiliary"))]
    items = {
        str(i): dict(role="error" if i == 1 else x["role"], first=x["role"])
        for i, x in enumerate(refs)
    }
    result = study.scores(refs, items, dict.fromkeys(range(3), "unknown"))
    assert result["regressions"] == 1 and result["previous"]["accuracy"] == 2 / 3


def test_recover_batch_with_receipt_only():
    assert sum(allocate(15, [5, 9, 12])) == 15
    with pytest.raises(ValueError):
        allocate(27, [5, 9, 12])
    money = sqlite3.connect(":memory:")
    for job in ("a", "b", "lost"):
        router.reserve(money, job, "vectors", 15, REVISED)
    money.executescript("""
        create table embedding_batches(batch,jobs,body_hash,total,generation);
        create table receipt(job,id);
        insert into embedding_batches values('batch','["a","b"]','hash',null,'gen1');
        update charges set value='[1,0]' where job!='lost';
    """)

    def receipt(req):
        assert req.method == "GET" and req.url.params["id"] == "gen1"
        return httpx.Response(
            200, json=dict(data=dict(id="gen1", model="model", total_cost=0.000018))
        )

    with httpx.Client(
        base_url="https://invalid.test/", transport=httpx.MockTransport(receipt)
    ) as c:
        reconcile(c, money, "model")
        reconcile(c, money, "model")
    assert money.execute("select sum(cost),count(cost) from charges").fetchone() == (18, 2)
    assert money.execute("select status from charges where job='lost'").fetchone() == ("pending",)
    with pytest.raises(RuntimeError):
        router.reserve(money, "lost", "vectors", 15, REVISED)
    with pytest.raises(RuntimeError):
        router.reserve(money, "over", "vectors", 50_000_000, dict(REVISED, vectors_rub=100))
    money.close()


def test_index_without_classifier(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    db = connect(tmp_path / "store.db")
    docs = {i: doc(i) for i in [1, 2, 3]}
    rows = {i: sample(i) for i in docs}
    with db:
        observe(db, rows.values())
    cfg = dict(
        REVISED,
        dimensions=2,
        partial=True,
        **flash_gate.LIMITS,
        arbitrations={},
        audits={},
        local=dict(
            model=MODEL,
            digest="f" * 64,
            rows={str(i): [d["source"], "semantic"] for i, d in docs.items()},
        ),
    )
    registry.record(db, 1, docs[1], "embedding", cfg, [1.0, 0.0])
    assert queue(db, docs, cfg) == 5
    assert queue(db, {1: dict(docs[1], commit="b" * 40)}, cfg) == 1
    rev = publish(
        tmp_path,
        db,
        dict(a=[1, 3], b=[1, 2], reasons={1: "fixture", 2: "other"}, summary=dict(gaps=[])),
        rows,
        docs,
        dict(rules="r11.5", method="router", dense=cfg),
    )
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(tmp_path / "public/preview.json"))
    monkeypatch.setenv("RADAR_LOCAL_SEARCH", str(tmp_path))

    def score(folder, digest, ids, text):
        assert ids == [1, 2, 3]
        return {1: 0.8, 2: 0.5, 3: 0.3} if "Notes" in text else {1: 0.31, 2: 0.6, 3: 0.9}

    monkeypatch.setattr(catalog, "local_scores", score)
    result = catalog.projects(
        rev, "b", "test", "", None, "", 0, "", 100, semantic=True, role="pending"
    )
    assert [row["id"] for row in result["items"]] == [2, 1]
    assert result["items"][0]["suggested"] and "textIds" not in result
    assert catalog.intersections(rev, "notes", "semantic", "all", 0)["total"] == 0
    hits = catalog.intersections(rev, "notes", "semantic", "all", 0, True)
    assert hits["hypothetical"] and [r["id"] for r in hits["items"]] == [2]
    assert hits["items"][0]["score"] == 0.5
    save(tmp_path / "public/revoked.json", [2])
    with pytest.raises(APIError):
        catalog.intersections(rev, "notes", "semantic", "all", 0, True)
    db.close()


def test_worker_offline_only(tmp_path):
    from tools.r11 import rotation

    bundle = dict(
        arbitrations={}, audits={}, blocked={}, binding="signed", reviewedBy=referee.VERSION
    )
    save(tmp_path / "private-review.json", bundle)
    save(
        tmp_path / "dense.json",
        dict(
            decision=flash.VERSION,
            binding=flash_gate.binding(),
            dimensions=4096,
            **flash_gate.LIMITS,
            privateReview=key(bundle),
        ),
    )
    config = rotation.configuration(tmp_path, {})
    assert config["dense"]["partial"] and not config["dense"]["admitted"]
    assert config["rules"] == "r11.5"
    save(tmp_path / "automatic.json", {})
    with pytest.raises(ValueError):
        rotation.configuration(tmp_path, {})
    (tmp_path / "automatic.json").unlink()
    save(tmp_path / "private-review.json", dict(bundle, audits={"1": "replace"}))
    with pytest.raises(ValueError):
        rotation.configuration(tmp_path, {})


def test_wrong_query_index(tmp_path):
    from github_radar.local_search import matrix

    pytest.importorskip("numpy")
    digest = "a" * 64
    (tmp_path / (digest + ".f32")).write_bytes(bytes(384 * 4))
    with pytest.raises(ValueError):
        matrix(tmp_path, digest, 1)
    with pytest.raises(ValueError):
        matrix(tmp_path, "../wrong", 1)
