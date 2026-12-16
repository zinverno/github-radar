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
