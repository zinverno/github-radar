"""Withhold contradicted binary claims *after* scoring, only in a private preview.

The objections identify exact signed answers. They cannot supply a replacement class,
approve any field, change a paid operation, or alter the frozen evaluation.
"""

import os
import sys
from contextlib import closing
from pathlib import Path

from tools.r11 import binary, claims, rotation, study
from tools.r11.acquire import save
from tools.r11.binary_metrics import LABELS, breakdown
from tools.r11.cohorts import connect
from tools.r11.publish import key, publish, read_projection
from tools.r11.unseen import lock, read


def objections(root, gate, entries):
    registration = read(root, "r118-freeze")
    labels = read(root, "r118-labels")
    if (
        gate["passed"]
        or gate["decision"] != binary.VERSION
        or registration["binding"] != gate["binding"]
        or registration["labels"] != key(labels)
        or registration["binding"] != binary.binding(root)
    ):
        raise ValueError("unbound preview evaluation")
    scores = binary.scores(root, entries)
    if breakdown(scores) != gate["binary"]:
        raise ValueError("changed predictions")
    return {
        entries[str(case["id"])]["seal"]
        for case, (truth, guess, _, _) in zip(labels["cases"], scores, strict=True)
        if truth != "unknown" and guess != "error" and LABELS[truth] != LABELS[guess]
    }


def withhold(entries, rejected):
    changed = set()
    for row in entries.values():
        if row.get("seal") not in rejected:
            continue
        before = study.reviewed(row, None)
        if "role" not in row["visibility"]["automatic"]:
            raise ValueError("expected an automatic role")
        changed.add(row["seal"])
        row["unresolved"] = dict(row["unresolved"], role="conflicting source review")
        masks = claims.visibility(row["entry"], row["checks"], row["unresolved"])
        row.update(visibility=masks, seal=key([row["proof"], masks, row["entry"]]))
        if study.reviewed(row, None) != before - {"role", "rationale", "aiFeature"}:
            raise ValueError("unexpected claim changes")
    if changed != rejected:
        raise ValueError("unknown objection")


def rebuild(root):
    state, where = root / "state", root / "reranked"
    gate = read(root, "quality-r118")
    if gate != binary.measure(root):
        raise ValueError("changed gate")
    original = read(state, "private-review")
    model = read(state, "dense")
    if original["binding"] != gate["binding"] or model["privateReview"] != key(original):
        raise ValueError("invalid private review")
    existing = "objections" in original
    if existing:
        original = read(root, "r118-original-review")
    config = rotation.configuration(state, {})
    cfg = config["dense"]
    rejected = objections(root, gate, original["arbitrations"])
    if not (root / "r118-original-review.json").exists():
        lock(root, "r118-original-review", original)
    if key(read(root, "r118-original-review")) != key(original):
        raise ValueError("changed original claims")
    withhold(original["arbitrations"], rejected)
    original["objections"] = sorted(rejected)
    cfg.update(arbitrations=original["arbitrations"], local=read(root, "local-index"))
    data, _ = read_projection(where)
    if data["summary"]["binaryPassed"] or data["summary"]["binding"] != gate["binding"]:
        raise ValueError("wrong source preview")
    if existing:
        if key(original) != model["privateReview"] or data["summary"].get("roleObjections") != len(
            rejected
        ):
            raise ValueError("changed publication review")
        for item in data["records"]:
            entry = original["arbitrations"].get(str(item["id"]))
            if entry and "role" in entry["unresolved"] and item["classification"] != "disputed":
                raise ValueError("visible disputed classification")
        print(data["version"], "verified", len(rejected), "objections")
        return
    selected = read(root / "replacement", "selection")
    a, b = set(selected["a"]), set(selected["b"])
    rows = {r["id"]: r for r in read(root / "replacement", "union") if r["id"] in b}
    rows.update({r["id"]: r for r in read(root / "rank", "top")["rows"] if r["id"] in a})
    for group in ("a", "b"):
        ranked = sorted((r for r in data["records"] if r[group]), key=lambda r: r[group])
        if [r["id"] for r in ranked] != selected[group]:
            raise ValueError("changed membership")
    selected.pop("baseline", None)
    selected["reasons"] = {int(i): v for i, v in selected["reasons"].items()}
    selected["summary"] = dict(data["summary"], roleObjections=len(rejected))
    docs = {i: root / f"flash-docs/{i}.json" for i in rows}
    cfg["failures"] = {
        row["id"]: row["analysisStatus"]
        for row in data["records"]
        if row["classification"] == "failed"
    }
    with closing(connect(state / "store.db")) as db:
        rev = publish(where, db, selected, rows, docs, config)
    # Each file is replaced atomically. A torn pair fails the worker's hash check.
    save(state / "private-review.json", original)
    save(state / "dense.json", dict(model, privateReview=key(original)))
    result, _ = read_projection(where)
    report = read(where, "report")
    save(where / "report.json", dict(report, version=rev, summary=result["summary"]))
    print(rev, "role objections", len(rejected))


if __name__ == "__main__":
    os.umask(0o077)
    rebuild(Path(sys.argv[1]))
