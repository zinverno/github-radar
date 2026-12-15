"""Private, read-only pilot and coverage previews. Carries the historical gaps forever."""

import json
import os
import sys
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import save
from tools.r11.cohorts import connect
from tools.r11.plan import binding, read_doc
from tools.r11.pricing import CONFIG
from tools.r11.publish import publish, read_projection, revoked, withdrawals
from tools.r11.worker import queue


def stage(root, original, panel="pilot"):
    probe = json.loads((root / "probe.json").read_bytes())
    if probe["binding"] != binding():
        raise ValueError("unverified model")
    cfg = dict(
        CONFIG,
        dimensions=probe["dimensions"],
        partial=True,
        **json.loads((root / "thresholds.json").read_bytes()),
    )
    selection = json.loads((original / "selection.json").read_bytes())
    control = json.loads((root / "control.json").read_bytes())
    selected = {r["id"] for r in control}
    if panel == "pilot":
        selected = set(json.loads((root / "pilot.json").read_bytes())["ids"])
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
        selected -= withdrawals(state / "public", db)
        rows = {
            r["id"]: r
            for r in json.loads((original / "union.json").read_bytes())
            if r["id"] in selected
        }
        docs = {i: root / f"docs/{i}.json" for i in rows}
        for i in rows:
            read_doc(root, i)
        a, b = ([i for i in selection[k] if i in rows] for k in ("a", "b"))
        summary = selection["summary"]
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
            dict(rules="r11.1-reviewed", method="router", dense=cfg),
        )
        data, _ = read_projection(where)
        save(
            where / "report.json", dict(version=revision, summary=data["summary"], pending=pending)
        )
        print(revision, pending, data["summary"]["statistics"]["all"]["extended"])


if __name__ == "__main__":
    os.umask(0o077)
    stage(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
