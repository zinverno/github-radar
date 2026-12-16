"""Private, read-only pilot and coverage previews. Carries the historical gaps forever."""

import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import save
from tools.r11.cohorts import connect, observe
from tools.r11.plan import binding, read_doc
from tools.r11.pricing import CONFIG, Policy
from tools.r11.publish import publish, read_projection, revoked, withdrawals
from tools.r11.registry import audits, job_key, witnesses
from tools.r11.worker import queue


def stage(root, original, panel="pilot", *, single=False):
    probe = json.loads((root / "probe.json").read_bytes())
    if probe["binding"] != binding():
        raise ValueError("unverified model")
    cfg = dict(
        CONFIG,
        dimensions=probe["dimensions"],
        partial=True,
        witnesses=witnesses(root),
        audits=audits(root),
        **json.loads((root / "thresholds.json").read_bytes()),
    )
    selection = json.loads((original / "selection.json").read_bytes())
    if single:
        from tools.r11 import flash, flash_gate
        from tools.r11.pricing import FLASH

        cfg.update(
            FLASH,
            decision=flash.VERSION,
            schema=flash.VERSION,
            binding=flash_gate.binding(),
            admitted=flash_gate.admitted(root),
            witnesses={},
            audits=flash_gate.audits(root),
        )
    elif (root / "freeze.json").exists():
        from tools.r11.decisions import version

        cfg["decision"] = version()
    control = json.loads((root / "control.json").read_bytes())
    selected = {r["id"] for r in control}
    if panel == "pilot":
        selected = set(json.loads((root / "pilot.json").read_bytes())["ids"])
    elif panel in ("radar", "reranked"):
        selected = set(selection["b"])
    elif panel != "coverage":
        raise ValueError("unexpected panel")
    state = root / "state"
    where = root / panel
    with closing(connect(state / "store.db")) as db:
        with db:
            hidden = revoked(original / "public/revoked.json") | {
                r["id"] for r in control if r["new"] == "unavailable"
            }
            db.executemany("update project set hidden=1 where id=?", [(i,) for i in hidden])
        denied = withdrawals(state / "public", db)
        selected -= denied
        rows = {
            r["id"]: r
            for r in json.loads((original / "union.json").read_bytes())
            if r["id"] in selected
        }
        docs = {i: root / f"docs/{i}.json" for i in rows}
        if panel == "reranked":
            # Compare the new ranking against exactly the same Radar membership.
            ranking = json.loads((root / "rank/top.json").read_bytes())
            valid = [r for r in ranking["rows"] if r["id"] not in denied]
            size = ranking["size"]
            top = valid[:size]
            if (
                len(valid) <= size
                or len({r["id"] for r in top}) != size
                or valid != sorted(valid, key=lambda r: (-r["stars"], r["id"]))
            ):
                raise ValueError("unverified rank")
            selection["a"] = [r["id"] for r in top]
            selection["summary"] = dict(
                end=ranking["end"],
                cut=top[-1]["stars"],
                next=valid[size]["stars"],
                witness=ranking["tie"],
                gaps=ranking["gaps"],
                historicalGaps=selection["summary"]["gaps"],
                finished=ranking["finished"],
            )
            with db:
                observe(db, top)
            for row in top:
                i = row["id"]
                rows[i] = row
                prepared = root / f"docs/{i}.json"
                docs[i] = prepared if prepared.exists() else root / f"new/{i}.json"
        with closing(sqlite3.connect(Policy(root).path)) as money:
            failures = dict(money.execute("select job,status from charges where status!='ok'"))
        if single:
            from tools.r11.flash_run import prepare

            cfg["blocked"] = failures
            docs = {i: root / f"flash-docs/{i}.json" for i in rows}
            folder = root / "flash-docs"
            folder.mkdir(mode=0o700, exist_ok=True)
            missing = [i for i, path in docs.items() if not path.is_file()]
            if missing:
                count = flash.tokenizer(root / "models")
                for i in missing:
                    save(docs[i], prepare(root, i, count))
        cfg["failures"] = {}
        for i in rows:
            doc = (
                read_doc(root, i)
                if docs[i].parent.name == "docs"
                else json.loads(docs[i].read_bytes())
            )
            if doc["lines"]:
                status = failures.get(job_key(i, doc, "analysis", cfg))
                if status in ("invalid", "uncertain", "rate-limit", "http-error", "pending"):
                    cfg["failures"][i] = status
        a, b = ([i for i in selection[k] if i in rows] for k in ("a", "b"))
        if panel == "radar":
            a = []
        summary = selection["summary"]
        if panel == "radar":
            summary = {k: summary[k] for k in ("end", "core", "gaps")}
        summary.update(a=len(a), b=len(b), both=len(set(a) & set(b)), union=len(rows), panel=panel)
        selection = dict(
            summary=summary, a=a, b=b, reasons={i: selection["reasons"][str(i)] for i in b}
        )
        pending = queue(db, docs, cfg)
        revision = publish(
            where,
            db,
            selection,
            rows,
            docs,
            dict(
                rules="r11.4" if single else "r11.3" if "decision" in cfg else "r11.1-reviewed",
                method="router",
                dense=cfg,
            ),
        )
        data, _ = read_projection(where)
        save(
            where / "report.json", dict(version=revision, summary=data["summary"], pending=pending)
        )
        print(revision, pending, data["summary"]["statistics"]["all"]["extended"])


if __name__ == "__main__":
    os.umask(0o077)
    stage(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], single="--flash" in sys.argv[4:])
