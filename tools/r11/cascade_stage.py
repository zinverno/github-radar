"""Publish a local preview only after replay of the immutable two-pass worker."""

import os
import sqlite3
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.r11 import cascade, preview_review, rotation
from tools.r11.acquire import save
from tools.r11.analysis import stats
from tools.r11.binary_metrics import LABELS, aggregate
from tools.r11.cohorts import connect, edition, select
from tools.r11.pricing import Policy
from tools.r11.publish import key, locked_public, publish, read_projection, switch
from tools.r11.unseen import read


def objections(cases, decisions, gate):
    """Apply the existing preview veto only after scoring the signed final answers."""
    answers = {str(c["id"]): decisions[str(c["id"])] for c in cases}
    if key(answers) != gate["answers"]:
        raise ValueError("changed final answers")
    rejected = set()
    for case in cases:
        s = str(case["id"])
        truth, final = LABELS[case["role"]], answers[s]["final"]
        prediction = LABELS.get(final, final)
        if truth != "unknown" and prediction in ("ai", "non-ai") and truth != prediction:
            rejected.add(s)
    return rejected


def overlay(row, decision, *, withheld=False):
    """The Flash role and dependent assertions were already withheld in the base pass."""
    check = decision["review"]
    if withheld:
        if (
            row["classification"] != "disputed"
            or row["role"] != "disputed"
            or row["analysisStatus"] != "disputed"
            or row.get("basis", {}).get("ai")
        ):
            raise ValueError("exposed disputed finding")
        return
    row["classificationSource"] = decision["source"]
    if check["status"] != "not-selected":
        row["binaryReview"] = (
            check["status"] if check["status"] != "ok" else check["result"]["verdict"]
        )
    if decision["final"] == "ai":
        if (
            row["classification"] != "disputed"
            or decision["first"] != "other"
            or check["status"] != "ok"
            or check["result"]["verdict"] != "AI"
        ):
            raise ValueError("unmasked or unverified correction")
        result = check["result"]
        ref = decision["request"]["packet"][result["refs"][0] - 1]
        if result["span"] not in ref[3]:
            raise ValueError("unbound proof")
        row.update(
            role="ai-only",
            roleOrigin="automatic",
            classification="ai",
            analysisStatus="ok",
            reasonCode=result["relation"],
            feature=None,
        )
        row["automaticFields"].append("classification")
        if row["status"] == "author":
            row["basis"]["ai"] = dict(line=ref[1], quote=result["span"])
    elif decision["final"] in LABELS and row["classification"] != LABELS[decision["final"]]:
        raise ValueError("decision and projection diverged")
    elif decision["final"] == "error":
        row.update(classification="failed", role="failed")
        if row["analysisStatus"] == "pending":
            row["analysisStatus"] = "uncertain"


def statistics(records):
    result = {}
    for group in ("a", "b", "both", "all"):
        rows = [
            r
            for r in records
            if group == "all" or (r["a"] and r["b"] if group == "both" else r[group])
        ]
        info = stats(rows)
        info["binary"] = aggregate(rows)
        for k, accepted in (("author", {"author"}), ("extended", {"author", "synthetic"})):
            items = [r for r in rows if r["status"] in accepted]
            info[k]["binary"] = aggregate(items)
            info[k]["aiOnly"] = sum(r["role"] == "ai-only" for r in items)
        result[group] = info
    return result


def membership(root, summary):
    """Keep the paid manifest immutable. Refill Radar only from already covered leaders."""
    selection = read(root, "replacement/selection")
    denied = set(read(root, "state/public/revoked"))
    a, b = selection["a"], selection["b"]
    top = read(root, "rank/top")
    available = [r for r in top["rows"] if r["id"] not in denied]
    if [r["id"] for r in available[: top["size"]]] != a:
        raise ValueError("ranking requires a new snapshot")
    rows = {r["id"]: r for r in read(root, "replacement/union") if r["id"] in b}
    rows.update({r["id"]: r for r in available[: len(a)]})
    keep = [rows[i] for i in b if i not in denied]
    if len(keep) < len(b):
        pool = [rows[i] for i in a if i not in b]
        selected, reasons = select(keep, pool, set(a), len(b), top["end"])
        if len(selected) != len(b) or not set(b) - denied <= selected.keys():
            raise ValueError("insufficient eligible reserves")
        for i in selected.keys() - set(b):
            selection["reasons"][str(i)] = "withdrawal/" + reasons[i]
        selection["b"] = list(selected)
        rows = {i: row for i, row in rows.items() if i not in denied}
    selection.pop("baseline", None)
    selection["reasons"] = {i: selection["reasons"][str(i)] for i in selection["b"]}
    selection["reasons"].update({i: "withdrawn" for i in denied.intersection(b)})
    selection["summary"] = dict(
        summary,
        both=len(set(a) & set(selection["b"])),
        union=len(rows),
        withdrawnSinceFreeze=len(b) - len(keep),
    )
    return selection, rows, {i: root / f"flash-docs/{i}.json" for i in rows}


@contextmanager
def receipts_at_enrollment(root, prior):
    """Replay the sealed cohort offline. Never change current withdrawals or publish this view."""
    root = root.resolve()
    before = set(read(root, "replacement/public/revoked"))
    current = set(read(root, "state/public/revoked"))
    if current == before:
        yield root
        return
    if (
        prior is None
        or not before < current
        or before != set(read(prior, "state/public/revoked"))
        or key(read(prior, "state/private-review")) != key(read(root, "state/private-review"))
    ):
        raise ValueError("unverified enrollment boundary")
    frozen = read(root, "r119-freeze")
    if any(
        not (root / f"r119-initial-{j}-final.json").is_file()
        for j in range(len(frozen["blocks"]["initial"]))
    ):
        raise ValueError("historical replay requires completed blocks")
    with TemporaryDirectory(dir=root.parent) as tmp:
        replay = Path(tmp)
        for f in root.iterdir():
            if f.name not in ("state", "reranked", "public"):
                (replay / f.name).symlink_to(f)
        state = replay / "state"
        state.mkdir(mode=0o700)
        for name in ("public", "private-review.json", "dense.json"):
            (state / name).symlink_to((prior / "state" / name).resolve())
        with (
            closing(sqlite3.connect(f"file:{prior}/state/store.db?mode=ro", uri=True)) as src,
            closing(sqlite3.connect((state / "store.db").as_uri(), uri=True)) as db,
        ):
            src.backup(db)
            db.execute("attach database ? as receipts", (f"file:{root}/state/store.db?mode=ro",))
            with db:
                db.execute(
                    "insert or ignore into main.artifact select * from receipts.artifact "
                    "where operation='router-analysis'"
                )
        yield replay


def verified(root):
    p = Policy(root, revised=True)
    frozen = cascade.freeze(root, p)
    gate = cascade.measure(root, p, frozen)
    if gate != read(root, "quality-r119"):
        raise ValueError("stale gate")
    phases = ["pilot"]
    if gate["passed"]:
        approval = read(root, "r119-initial")
        cascade.require(gate, frozen, approval["gate"])
        if approval["plan"] != frozen["initial"]:
            raise ValueError("unverified bulk manifest")
        phases.append("initial")
    elif (root / "r119-initial.json").exists():
        raise ValueError("initial despite refusal")
    entries, decisions = {}, {}
    for phase in phases:
        for index in range(len(frozen["blocks"][phase])):
            group, results = cascade.process(root, p, frozen, phase, index)
            if set(results) & decisions.keys():
                raise ValueError("duplicate membership")
            entries.update({s: v for s, v in group.items() if v["technical"]})
            decisions.update(results)
    return gate, entries, decisions


def rebuild(root, prior=None):
    with receipts_at_enrollment(root, prior) as archive:
        gate, entries, decisions = verified(archive)
    state, where = root / "state", root / "reranked"
    config = rotation.configuration(state, {})
    cfg = config["dense"]
    if cfg["arbitrations"].keys() & decisions.keys():
        raise ValueError("new work overlaps reviewed cards")
    # Keep historical masks intact. A corrected binary property has no detailed role.
    rejected = objections(read(root, "r119-labels")["cases"], decisions, gate)
    cascade.checkpoint(
        root,
        "r119-preview-veto",
        dict(proof=key(gate), seals=sorted(entries[s]["seal"] for s in rejected)),
        True,
    )
    corrections = {s for s, d in decisions.items() if d["final"] == "ai"}
    preview_review.withhold(entries, {entries[s]["seal"] for s in rejected | corrections})
    cfg["arbitrations"].update(entries)
    old, _ = read_projection(where)
    cfg["failures"] = {
        x["id"]: x["analysisStatus"] for x in old["records"] if x["classification"] == "failed"
    }
    cfg["failures"].update(
        {int(s): d["flashStatus"] for s, d in decisions.items() if d["final"] == "error"}
    )
    selection, rows, docs = membership(root, old["summary"])
    denied = set(read(state, "public/revoked"))
    if not (set(map(int, decisions)) - denied) <= rows.keys():
        raise ValueError("unknown member")
    folder = root / "listed" if selection["summary"]["withdrawnSinceFreeze"] else root
    if folder != root and not (folder / "local-index.json").exists():
        from tools.r11.local import build

        folder.mkdir(mode=0o700, exist_ok=True)
        build(folder, root.parent / "local", docs)
    cfg.update(local=read(folder, "local-index"), binaryPassed=gate["passed"])
    expected = {i: v for i, v in read(root, "local-index")["rows"].items() if int(i) in rows}
    if cfg["local"]["rows"] != expected:
        raise ValueError("changed text membership")
    with closing(connect(state / "store.db")) as db:
        # Do not record the pre-overlay view as another R11.8 edition in the real store.
        with TemporaryDirectory(dir=root) as tmp:
            with closing(connect(Path(tmp) / "scratch.db")) as scratch:
                db.backup(scratch)
                publish(Path(tmp), scratch, selection, rows, docs, config)
            data, _ = read_projection(Path(tmp))
            if folder != root:
                # Preserve the enrollment index separately for historical risk replay.
                from github_radar.local_search import checksum

                index = folder / "indexes"
                index.mkdir(mode=0o700, exist_ok=True)
                for src in (Path(tmp) / "indexes").iterdir():
                    dest = index / src.name
                    if not dest.exists():
                        os.link(src, dest)
                    elif checksum(src) != checksum(dest):
                        raise ValueError("conflicting visibility index")
        for row in data["records"]:
            s = str(row["id"])
            d = decisions.get(s)
            if d:
                overlay(row, d, withheld=s in rejected)
        summary = data["summary"]
        for field in (
            "a",
            "b",
            "both",
            "union",
            "gaps",
            "matrix",
            "passages",
            "textIndex",
            "textIds",
        ):
            if summary[field] != old["summary"][field]:
                raise ValueError("changed union or index")
        score = gate["binary"]["all"]
        summary.update(
            rules="r11.9",
            reviewedBy=cascade.VERSION,
            binaryReview=cascade.VERSION,
            binaryProof=key(gate),
            binaryControl=dict(correct=score["correct"], total=score["n"]),
            roleObjections=len(read(state, "private-review")["objections"]) + len(rejected),
            binding=gate["binding"],
            statistics=statistics(data["records"]),
        )
        selection["summary"] = summary
        version = key([summary, data["records"], data["details"], data["pages"], data["titles"]])
        data["version"] = version
        with db:
            edition(db, version, "r11.9", selection)
        with locked_public(where / "public", db) as denied:
            switch(where / "public", data, denied)
    if read_projection(where)[0]["version"] != version:
        raise ValueError("failed switch")
    pending = summary["statistics"]["all"]["binary"]["pending"]
    save(where / "report.json", dict(version=version, summary=summary, pending=pending))
    print(version, len(decisions), pending, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    rebuild(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
