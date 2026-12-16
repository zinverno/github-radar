"""Accounting and gate tests, offline and independent of the closed corpus."""

from unittest.mock import Mock

import pytest
from tools.r11 import binary, quality
from tools.r11.binary_metrics import aggregate, breakdown, criteria, interval, metrics, status
from tools.r11.publish import key


def test_replay_three_way_control_and_abstention():
    pairs = []
    for truth, counts in zip(
        ("primary", "auxiliary", "other"),
        [(54, 12, 5, 0), (1, 19, 3, 0), (0, 2, 53, 1)],
        strict=True,
    ):
        for guess, n in zip(("primary", "auxiliary", "other", "error"), counts, strict=True):
            pairs.extend([(truth, guess)] * n)
    result = metrics(pairs)
    assert (result["correct"], result["n"], result["covered"]) == (139, 150, 149)
    assert result["macroF1"] == pytest.approx(0.9255189255)
    assert result["classes"]["ai"]["precision"] == 86 / 88
    assert result["classes"]["non-ai"]["recall"] == 53 / 56
    assert result["accuracy95"] == pytest.approx([0.873464, 0.958561], abs=1e-6)
    assert interval(0, 0) is None
    abstained = metrics([("other", "unknown"), ("unknown", "primary"), ("primary", "error")])
    assert abstained["n"] == 2 and abstained["accuracy"] == abstained["macroF1"] == 0
    assert abstained["unclear"] == {"ai": 1}


def test_strict_gate_and_independent_previous_only():
    rows = [("primary", "auxiliary", False, True)] * 65 + [("other", "other", True, False)] * 70
    rows.extend([("other", "error", False, False)] * 15)
    assert not criteria(breakdown(rows))["accuracy"]
    rows[-1] = ("other", "other", False, False)
    assert all(criteria(breakdown(rows)).values())
    assert not criteria(breakdown([("other", "other", False, False)]))["resolved"]


def test_denominator_excludes_unknown_and_all_failures():
    data = []
    for role, operation in [
        ("primary", "ok"),
        ("auxiliary", "ok"),
        ("other", "ok"),
        ("pending", "invalid"),
        ("unknown", "ok"),
        ("pending", "missing"),
        ("unavailable", "insufficient"),
        ("disputed", "disputed"),
    ]:
        data.append(
            dict(
                classification=status(role, operation),
                role=role,
                roleOrigin="automatic" if operation == "ok" else None,
                technologies=["Rust", "rust"],
                tagAI=False,
            )
        )
    result = aggregate(data)
    assert result["decided"] == 3 and result["share"] == 2 / 3
    assert all(
        result[k] == 1 for k in ("nonAI", "unknown", "failed", "pending", "disputed", "unavailable")
    )
    assert result["technologies"] == [("rust", 8)]
    assert aggregate([])["share"] is None


def test_freeze_is_single_use_and_initial_requires_sealed_gate(tmp_path, monkeypatch):
    (tmp_path / "r118-panel.json").touch()
    with pytest.raises(ValueError, match="one draw"):
        binary.draw(tmp_path)
    gate = dict(
        binary={"all": {}}, decision=binary.VERSION, passed=False, checks={"accuracy": False}
    )
    mock = Mock()
    monkeypatch.setattr(binary, "measure", lambda root: gate)
    monkeypatch.setattr(binary.extended, "_execute", mock)
    assert quality.measure(tmp_path) == gate
    binary.finish(tmp_path)
    with pytest.raises(ValueError, match="quality"):
        binary.initial(tmp_path, key(gate))
    gate["passed"] = True
    with pytest.raises(ValueError, match="changed gate"):
        binary.finish(tmp_path)
    mock.assert_not_called()


def test_selection_disjoint_and_no_extra_draw():
    pool = [
        (
            dict(
                id=i,
                lang="zh" if i < 75 else "en",
                role="auxiliary" if i < 10 else "other" if i >= 100 else "unknown",
            ),
            i < 70,
            i < 40,
        )
        for i in range(200)
    ]
    assert len(binary.select(pool)) == 150
    with pytest.raises(ValueError):
        binary.select(pool[:140])


def test_search_reuses_only_the_same_text_and_index(tmp_path, monkeypatch):
    from github_radar import local_search

    np = pytest.importorskip("numpy")
    encode = Mock(return_value=np.array([[1.0]]))
    monkeypatch.setattr(local_search, "encoder", lambda _: encode)
    monkeypatch.setattr(local_search, "matrix", lambda *_: np.array([[0.5], [0.2]]))
    query = local_search.scores
    query(tmp_path, "one", [1, 2], "заметки").clear()
    assert query(tmp_path, "one", [1, 2], "заметки") == {1: 0.5}
    assert encode.call_count == 1
    assert query(tmp_path, "one", [2, 1], "заметки") == {2: 0.5}
    query(tmp_path, "two", [2, 1], "заметки")
    query(tmp_path, "two", [2, 1], "notes")
    assert encode.call_count == 4


def test_binary_publication_without_relabeling(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    from tools.r11 import assessment, flash, flash_gate, registry
    from tools.r11.cohorts import connect, observe
    from tools.r11.preview_review import withhold
    from tools.r11.pricing import REVISED
    from tools.r11.publish import publish
    from tools.r11.test_catalog import sample
    from tools.r11.test_flash import answer, doc

    from github_radar.api.errors import APIError
    from github_radar.api.routes import catalog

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
        reviewedBy=binary.VERSION,
        audits={},
        binaryPassed=False,
    )
    entries = cfg["arbitrations"]
    for i, role in [(1, "auxiliary"), (2, "other")]:
        item = dict(answer(), role=role, technology=[dict(label="notebook", ref=1)])
        registry.record(db, i, docs[i], "analysis", cfg, item)
        registry.record(db, i, docs[i], "embedding", cfg, [float(i), 1.0])
        entries[str(i)] = assessment.project(
            flash.expand(item, docs[i]),
            item,
            str(i),
            registry.job_key(i, docs[i], "analysis", cfg),
            {},
        )
    rejected = {entries["2"]["seal"]}
    withhold(entries, rejected)
    assert entries["2"]["first"] == entries["2"]["role"] == "other"
    with pytest.raises(ValueError, match="unknown objection"):
        withhold(entries, rejected)
    rev = publish(
        tmp_path,
        db,
        dict(a=[1, 3], b=[1, 2], reasons={1: "a", 2: "b"}, summary=dict(gaps=[])),
        rows,
        docs,
        dict(rules="r11.8", method="router", dense=cfg),
    )
    db.close()
    monkeypatch.setenv("RADAR_CATALOG_POINTER", str(tmp_path / "public/preview.json"))

    def search(**kwargs):
        return catalog.projects(rev, "all", "private notes", "", None, "", 0, "", 100, **kwargs)

    result = search(classification="ai", technology="NOTEBOOK", role="auxiliary")
    assert result["total"] == 1 and "_terms" not in result["items"][0]
    assert search(classification="non-ai")["total"] == 0
    assert search(support="codex")["total"] == 0
    vetoed = catalog.project(rev, 2)["focus"]
    assert vetoed["classification"] == "disputed" and vetoed["descriptions"][1] == "A notebook."
    assert "ai" not in vetoed["basis"] and vetoed["technologies"] == ["notebook"]
    with pytest.raises(APIError):
        catalog.project(rev, 2, classification="ai")
    overview = catalog.overview("both", "ai")
    assert not overview["pairs"] and overview["automaticPairs"] == [("notes/semantic", 1)]
    assert catalog.intersections(rev, "notes", "semantic", "all", 0)["total"] == 0
    auto = catalog.intersections(
        rev, "notes", "semantic", "all", 0, automatic=True, classification="ai"
    )
    assert auto["total"] == 1 and auto["automatic"] and not auto["hypothetical"]
    with pytest.raises(APIError):
        catalog.intersections(rev, "notes", "semantic", "all", 0, inferred=True, automatic=True)
    report = catalog.report(rev, True)
    stats = report["summary"]["statistics"]
    assert stats["all"]["binary"]["decided"] == stats["both"]["binary"]["ai"] == 1
    assert stats["b"]["binary"]["disputed"] == stats["a"]["binary"]["pending"] == 1
    assert {x["classification"] for x in report["members"]} == {"ai", "disputed", "pending"}
    assert all(
        not {"_terms", "roleEvidence", "en", "lines", "basis"} & x.keys() for x in report["members"]
    )
