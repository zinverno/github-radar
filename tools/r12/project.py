"""Offline R12 edition. Reproduce completed operations before exposing the local preview."""

import argparse
import json
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.r11 import (
    assessment,
    cascade,
    cascade_stage,
    claims,
    cohorts,
    negative,
    preview_review,
    rotation,
    study,
)
from tools.r11.acquire import save
from tools.r11.pricing import Policy
from tools.r11.publish import key, locked_public, publish, read_projection, switch
from tools.r11.unseen import read
from tools.r12 import execute, permit, prepare


def rebind(decision, raw):
    """Only re-anchor unchanged excerpts under the same heading. Keep the receipt immutable."""
    if decision["source"] != "pro":
        return decision
    review = decision["review"]
    result = review["result"]
    packet = list(decision["request"]["packet"])
    for n in result["refs"]:
        idx, line, heading, quote = packet[n - 1]
        section = ""
        hits = []
        for number, text in raw:
            if text.startswith("#"):
                section = text[:80]
                title = ""
            else:
                title = section
            if heading == title and quote in text:
                hits.append(number)
        if line not in hits and len(hits) != 1:
            return None
        packet[n - 1] = [idx, line if line in hits else hits[0], heading, quote]
    negative.parse(negative.dump(result), packet, raw)
    return dict(decision, request=dict(decision["request"], packet=packet))


def carry_veto(previous, audit, row, correction=False):
    """Keep negative masks for repeated assertions. A changed source never earns approval."""
    allowed = study.reviewed(previous, audit)
    before = claims.inventory(previous["entry"])
    if correction:
        # The old binary correction replaced the Flash role, not the other field masks.
        allowed.update(("role", "rationale", "aiFeature"))

    def assertion(k, item):
        claim = item["claim"]
        return k.split(".")[0], key(claim["quote"] if k == "purpose" and claim else claim)

    denied = {assertion(k, v) for k, v in before.items() if k not in allowed}
    # Legacy dispute resolution could rewrite a field (e.g. the rationale) after Flash.
    # Rebinding that same paid answer must not unhide its earlier revision.
    hidden = before.keys() - allowed if previous["job"] == row["job"] else set()
    checks = row["checks"].copy()
    unresolved = row["unresolved"].copy()
    for field, item in claims.inventory(row["entry"]).items():
        if field in hidden or assertion(field, item) in denied:
            if field == "role":
                unresolved["role"] = "previous objection"
            else:
                checks[field] = dict(verdict="uncertain", reason="previous objection")
    masks = claims.visibility(row["entry"], checks, unresolved)
    row.update(
        checks=checks,
        unresolved=unresolved,
        visibility=masks,
        seal=key([row["proof"], masks, row["entry"]]),
    )
    study.reviewed(row, None)


def configuration(root, plan, fresh, results, old):
    state = root / "state"
    config = rotation.configuration(state, {})
    cfg = config["dense"]
    history = read(root, "origin")
    previous = cfg["arbitrations"] | history["entries"]
    old_decisions = history["decisions"]
    old_errors = {
        str(r["id"]): r["analysisStatus"] for r in old["records"] if r["classification"] == "failed"
    }
    entries, decisions, failures = {}, {}, {}
    moved = []
    for s, item in plan.items():
        if not item["jobs"] or s in results:
            continue
        if s in old_errors:
            failures[int(s)] = old_errors[s]
            continue
        prev = previous.get(s)
        if not prev or prev["job"] != item["jobs"]["analysis"]["job"]:
            raise ValueError("unaccounted analysis")
        if item["raw"] != prev["entry"]["fullText"]:
            moved.append(int(s))
        else:
            entries[s] = prev
        if s in old_decisions:
            decisions[s] = old_decisions[s]
    changes = assessment.results(root, Policy(root, revised=True), moved, primary=True)
    for s in changes:
        if s in decisions:
            new = rebind(decisions[s], study.full(root, study.source(root, int(s))))
            if new is None:
                del decisions[s]
                preview_review.withhold(changes, {changes[s]["seal"]})
            else:
                decisions[s] = new
    decisions.update(results)
    for s, d in results.items():
        if d["final"] == "error":
            failures[int(s)] = d["flashStatus"]
    changes.update(fresh)
    corrections = {s for s in changes if decisions.get(s, {}).get("source") == "pro"}
    preview_review.withhold(changes, {changes[s]["seal"] for s in corrections})
    for s, row in changes.items():
        if s in previous:
            carry_veto(
                previous[s],
                cfg["audits"].get(s),
                row,
                correction=old_decisions.get(s, {}).get("source") == "pro",
            )
    entries.update(changes)
    withheld = {
        s
        for s, d in decisions.items()
        if d["final"] != "error"
        and d["source"] != "pro"
        and "role" not in study.reviewed(entries[s], cfg["audits"].get(s))
    }
    if set(entries) & set(map(str, failures)) or len(entries) + len(failures) != sum(
        bool(v["jobs"]) for v in plan.values()
    ):
        raise ValueError("inconsistent analysis coverage")
    cfg.update(
        arbitrations=entries, failures=failures, local=read(root, "local-index"), binaryPassed=True
    )
    return config, decisions, withheld


def rebuild(root, digest):
    entries, results = execute.run(root, digest, write=False)
    plan = read(root, "current-corpus")
    folder = root.parent / "capture"
    membership, rows = prepare.membership(folder)
    old, pointer = read_projection(root.parent.parent / "r119/data/reranked")
    if pointer != read(root, "origin")["pointer"]:
        raise ValueError("changed historical catalog")
    config, decisions, withheld = configuration(root, plan, entries, results, old)
    selection = read(folder, "selection")
    selection.pop("baseline", None)
    selection["reasons"] = {int(i): reason for i, reason in selection["reasons"].items()}
    selection["summary"].update(finished=read(root, "rank/top")["finished"])
    docs = {i: root / f"flash-docs/{i}.json" for i in rows}
    local = config["dense"]["local"]["rows"]
    if {s: v["source"] for s, v in plan.items() if v["jobs"]} != {
        s: v[0] for s, v in local.items()
    }:
        raise ValueError("incomplete text search")
    state, where = root / "state", root / "reranked"
    target = where / "indexes"
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(cohorts.connect(state / "store.db")) as db:
        with db:
            for i, path in docs.items():
                doc = json.loads(path.read_bytes())
                db.execute(
                    "insert or ignore into document values(?,?,?,?)",
                    (i, doc["source"], doc["commit"], json.dumps(doc, ensure_ascii=False)),
                )
        # R11's pre-overlay edition must never become the actual catalog or its rollback target.
        with TemporaryDirectory(dir=root) as tmp:
            with closing(cohorts.connect(Path(tmp) / "scratch.db")) as scratch:
                db.backup(scratch)
                publish(Path(tmp), scratch, selection, rows, docs, config)
            data, _ = read_projection(Path(tmp))
            for src in (Path(tmp) / "indexes").iterdir():
                dest = target / src.name
                if not dest.exists():
                    os.link(src, dest)
                elif permit.sha(src) != permit.sha(dest):
                    raise ValueError("conflicting index")
        for row in data["records"]:
            s = str(row["id"])
            if s in decisions:
                cascade_stage.overlay(row, decisions[s], withheld=s in withheld)
        summary = data["summary"]
        original = old["summary"]
        summary.update(
            rules="r12",
            reviewedBy=cascade.VERSION,
            binaryReview=cascade.VERSION,
            binaryProof=original["binaryProof"],
            binaryControl=original["binaryControl"],
            controlEdition=original["rules"],
            historicalGaps=original["gaps"],
            searchGaps=len(summary["gaps"]),
            binding=digest,
            membership=key(membership),
            statistics=cascade_stage.statistics(data["records"]),
        )
        if summary["statistics"]["all"]["binary"]["pending"]:
            raise ValueError("incomplete projection")
        selection["summary"] = summary
        version = key([summary, data["records"], data["details"], data["pages"], data["titles"]])
        data["version"] = version
        with db:
            cohorts.edition(db, version, "r12", selection)
        with locked_public(where / "public", db) as denied:
            if not set(read(state, "public/revoked")) <= denied:
                raise ValueError("withdrawal missing in edition")
            switch(where / "public", data, denied)
    if read_projection(where)[0]["version"] != version:
        raise ValueError("wrong pointer")
    save(where / "report.json", dict(version=version, summary=summary))
    print("R12", version, len(rows), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("registration")
    args = parser.parse_args()
    os.umask(0o077)
    rebuild(args.folder.resolve() / "data", args.registration)
