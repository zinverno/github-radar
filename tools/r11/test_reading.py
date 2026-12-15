import hashlib
import json
import sqlite3

import pytest
from tools.r11 import router
from tools.r11.analysis import analyze
from tools.r11.cases import CASES
from tools.r11.documents import matches_blob
from tools.r11.pricing import CONFIG, rates
from tools.r11.reading import outline, select
from tools.r11.repair import meaningful
from tools.r11.sources import sanitized


@pytest.mark.parametrize("phrase,expected", CASES)
@pytest.mark.parametrize("index", [0, 6, 18, 70])
def test_position(phrase, expected, index):
    before = [f"Introduction {j}" for j in range(index)]
    after = [f"Appendix {j}: " + "filler " * 40 for j in range(500)]
    text = "\n".join(["[Home](#home)", "![badge](https://shields.io)", *before, phrase, *after])
    headings, rows = outline(sanitized(text))
    assert [index + 3, phrase] in select(rows, lambda s: len(s) // 3)
    if phrase == CASES[0][0]:
        assert analyze(list(enumerate([*before, phrase], 1)))["role"] == (
            expected if index == 0 else "unknown"
        )


def test_whole_document():
    text = (
        "start\n"
        + "q " * 18000
        + "\n## Usage\n```sh\napp --sync notes\n```\n| search | supported |\nEnd."
    )
    headings, rows = outline(sanitized(text))
    assert 3 in headings
    assert {1, 3, 5, 7, 8} <= {n for n, _ in select(rows, len)}
    for algo in (hashlib.sha1, hashlib.sha256):
        oid = algo(b"blob 3\0abc").hexdigest()
        assert matches_blob(b"abc", oid) and not matches_blob(b"xyz", oid)
    assert not sanitized(
        "name@example.com\n-----BEGIN PRIVATE KEY-----\nvalue\n-----END PRIVATE KEY-----"
    )


def test_redirect_is_not_a_purpose():
    assert not meaningful([[1, "packages/evlog/README.md"], [2, "</picture>"]])
    assert not meaningful([[1, "Coming soon."]])
    assert meaningful([[1, "<p>Lossless audio compressor.</p>"]])
    assert meaningful([[1, "支持离线同步的编辑器"]])


def test_lifetime(tmp_path, monkeypatch):
    cfg = dict(daily_rub=1000, pilot_rub=50, initial_rub=1000, total_rub=1000)
    db = sqlite3.connect(tmp_path / "cost")
    router.reserve(db, "probe", "pilot", 50_000_000, cfg)
    monkeypatch.setattr(router, "now", lambda: "2027-01-03T00:00:00Z")
    with pytest.raises(RuntimeError, match="ceiling"):
        router.reserve(db, "extra", "pilot", 1, cfg)
    router.reserve(db, "work", "initial", 950_000_000, cfg)
    monkeypatch.setattr(router, "now", lambda: "2027-01-04T00:00:00Z")
    with pytest.raises(RuntimeError, match="lifetime"):
        router.reserve(db, "more", "initial", 1, cfg)
    with pytest.raises(RuntimeError, match="review"):
        router.reserve(db, "work", "initial", 1, cfg)


def test_quote_restrictions():
    e = dict(line=2, quote="Contributors may use Claude Code")
    a = dict(
        ru="Архиватор",
        en="Backup",
        product="utility",
        purpose=e,
        tasks=[],
        directions=[],
        technology=[],
        interactions=[],
        aiFeature=None,
        role="other",
        reason="none",
        rationale="Backup",
        roleEvidence=e,
        claude=dict(label="support", evidence=e),
        codex=dict(label="absent", evidence=None),
    )
    with pytest.raises(ValueError, match="contributor"):
        router.validate(json.dumps(a), [[2, e["quote"]]])
    a["claude"]["label"] = "mention"
    assert router.validate(json.dumps(a), [[2, e["quote"]]])["codex"]["evidence"] is None
    with pytest.raises(ValueError):
        router.validate(json.dumps(a)[:-3], [[2, e["quote"]]])
    with pytest.raises(ValueError):
        rates("embedding", CONFIG, dict(id=CONFIG["embedding"], endpoints=[]))
