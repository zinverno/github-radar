"""Verify aggregate arithmetic and anonymized audit coverage. No service access."""

import hashlib
import json
from collections import Counter
from pathlib import Path

CLASSES = ("primary", "auxiliary", "other")
STEPS = ("before", "repair", "r112", "r113")


def score(rows, step, reference):
    direct = [x for x in rows if x["truth"] in CLASSES]
    matrix = {c: dict(Counter(x[step] for x in direct if x["truth"] == c)) for c in CLASSES}
    metrics = {}
    for c in CLASSES:
        tp = matrix[c].get(c, 0)
        n = sum(matrix[c].values())
        predicted = sum(row.get(c, 0) for row in matrix.values())
        metrics[c] = dict(
            tp=tp,
            n=n,
            precision=tp / predicted if predicted else 0,
            recall=tp / n if n else 0,
            f1=2 * tp / (n + predicted) if n + predicted else 0,
        )
    old = [x for x in direct if x["old"] == "unknown"]
    correct = sum(x[step] == x["truth"] for x in direct)
    return dict(
        correct=correct,
        n=len(direct),
        accuracy=correct / len(direct),
        matrix=matrix,
        classes=metrics,
        macroF1=sum(v["f1"] for v in metrics.values()) / 3,
        oldCorrect=sum(x[step] == x["truth"] for x in old),
        old=len(old),
        overconfident=sum(x[step] in CLASSES and x["truth"] == "unknown" for x in rows),
        errors=sum(x[step] == "error" for x in direct),
        fixed=[x["index"] for x in direct if x[step] == x["truth"] != x[reference]],
        regressed=[x["index"] for x in direct if x[step] != x["truth"] == x[reference]],
    )


def summarize(rows):
    results = {s: score(rows, s, STEPS[max(0, j - 1)]) for j, s in enumerate(STEPS)}
    results["net"] = score(rows, "r113", "before")
    results["oracle"] = sum(
        x["truth"] in CLASSES and x["truth"] in (x["before"], x["second"]) for x in rows
    )
    return results


def verify(root):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    files = set()
    for line in (root / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        p = root / name
        if (
            p.name != name
            or name in files
            or p.is_symlink()
            or hashlib.sha256(p.read_bytes()).hexdigest() != sha
        ):
            raise ValueError("archive checksum mismatch")
        files.add(name)
    if files != {p.name for p in root.iterdir() if p.is_file()} - {"SHA256SUMS"}:
        raise ValueError("incomplete manifest")
    study = read("diagnostic")
    for name in ("heldout", "fresh", "unseen"):
        panel = study[name]
        rows = panel["rows"]
        assert [x["index"] for x in rows] == list(range(64))
        for x in rows:
            assert x["repair"] == (
                x["second"] if x["kind"] == "card" and x["status"] == "ok" else x["before"]
            )
            if x["status"] != "ok":
                assert x["second"] is None
            if x["kind"] != "none":
                assert x["question"] == ("question-2" if name == "unseen" else "question-1")
        assert summarize(rows) == panel["results"]
    final = study["unseen"]["results"]
    assert [final[k]["correct"] for k in STEPS[:3]] == [49, 53, 47]
    assert [study[k]["results"]["oracle"] for k in ("heldout", "fresh", "unseen")] == [52, 56, 57]
    assert len(final["repair"]["fixed"]) == len(final["r112"]["fixed"]) == 4
    assert len(final["r112"]["regressed"]) == 10
    audit = read("checks")
    assert len(audit["original"]) == 135 and len(audit["candidate"]) == 158
    for stage in ("original", "candidate"):
        notes = audit[stage]
        assert len({(n["panel"], n["index"]) for n in notes}) == len(notes)
        assert all(len(n["proof"]) == 64 and n["fields"] for n in notes)
        for n in notes:
            assert {"ru", "en", "role", "product", "purpose", "rationale"} <= n["fields"].keys()
            assert all(len(v["proof"]) == 64 and v["reason"] for v in n["fields"].values())
            assert all(
                v["verdict"] in {"supported", "uncertain", "rejected"} for v in n["fields"].values()
            )
    stats = read("inventory")
    assert stats["vectors"] == 289 and stats["priorVectors"] == 225
    for stage in ("original", "candidate"):
        counts = Counter(v["verdict"] for n in audit[stage] for v in n["fields"].values())
        assert counts == stats[stage]["fields"]
        assert (
            sum(
                all(v["verdict"] == "supported" for v in n["fields"].values()) for n in audit[stage]
            )
            == stats[stage]["full"]
        )
    failures = read("pilot")
    assert len(failures) == 95 and sum(not v["previous"] for v in failures) == 23
    assert all(v["vector"] and v["visible"] and v["primary"] == "ok" for v in failures)
    records = {n["index"]: n["fields"] for n in audit["candidate"] if n["panel"] == "pilot"}
    assert len(records) == 95
    for v in failures:
        if not v["previous"]:
            assert (
                v["status"] == "invalid" and v["kind"] == "role" and v["question"] == "question-1"
            )
        verified = all(
            f["verdict"] == "supported"
            for k, f in records[v["index"]].items()
            if k.split(".")[0] not in ("tasks", "technology", "directions", "interactions")
        )
        assert v["pair"] == (v["resolved"] and verified)
    assert sum(v["pair"] for v in failures) == 5
    budget = read("budget")
    assert budget["charged"] + budget["reserved"] + budget["pilotRemaining"] == 50_000_000
    assert budget["pilotRemaining"] + 950_000_000 == budget["lifetimeRemaining"]
    assert budget["newCharges"] == budget["probes"] == 0 and budget["holds"] == 13
    ctrl = budget["control"]
    assert ctrl["maximum"] == ctrl["analysis"] + ctrl["embedding"] + ctrl["review"]
    assert (
        budget["shortfall"]
        == ctrl["maximum"] + sum(budget["repairs"].values()) - budget["pilotRemaining"]
    )
    assert not budget["opened"] and not budget["initial"]
    api = read("api")
    assert api["reranked"]["size"] == dict(a=3000, b=3000, both=213, all=5787)
    assert api["radar"]["size"] == dict(a=0, b=3000, both=0, all=3000)
    assert api["reranked"]["vectors"] == 289 and all(d["gateBlocked"] for d in api.values())
    assert len(stats["gaps"]) == 3 and stats["revokedReturned"] == 0
    for name in api:
        a = stats["catalog"][name]
        assert sum(a[k] for k in ("missing", "analyzed", "disputed", "failed")) == a["n"]
        assert sum(a[k] for k in (*CLASSES, "unknown")) == a["analyzed"]
    worker = read("worker")
    assert (
        worker["replayed"]
        and worker["recordedPool"]
        and not worker["paid"]
        and not worker["published"]
    )
    assert (
        sum(n for _, state, n in worker["operations"] if state in ("waiting", "failed"))
        == worker["pending"]
    )
    for pos in (read("position"), read("historical-position")):
        assert pos["correct"] == pos["n"] == len(pos["cases"]) == 40 and not pos["toolErrors"]
        assert [(x["case"], x["pos"]) for x in pos["cases"]] == [
            (i, n) for i in range(10) for n in (0, 6, 18, 70)
        ]
        for x in pos["cases"]:
            assert x["correct"] and x["valid"] and len(x["proof"]) == 64
            assert x["tools"] == {5: ["mention", "absent"], 6: ["comparison", "comparison"]}.get(
                x["case"], ["absent", "absent"]
            )
    print("R11.3 diagnostics verified. No new blind panel, admission or initial pass.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    verify(Path(__file__).parent)
