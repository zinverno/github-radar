"""Verify the frozen sample offline. Only --execute can submit data to RouterAI."""

import argparse
import json
import os
import sqlite3
import tomllib
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import digest, now
from tools.r11.analysis import content
from tools.r11.evidence import pilot
from tools.r11.publish import key, read_projection, revoked


def sources(root, manifest, db):
    if manifest != pilot(root):
        raise ValueError("review sample has changed")
    data, _ = read_projection(root)
    if data["version"] != manifest["revision"]:
        raise ValueError("edition changed")
    selected = {}
    for case in manifest["cases"]:
        i = case["id"]
        if case["status"] == "insufficient":
            continue
        sha = data["details"][str(i)]["commit"]
        row = db.execute(
            """select d.data from document d join project p on p.id=d.id
               where d.id=? and d.source=? and d.sha=? and p.hidden=0""",
            (i, case["source"], sha),
        ).fetchone()
        if not row:
            raise ValueError("missing or withdrawn document")
        doc = json.loads(row[0])
        lines = content(doc["lines"])
        if not lines or key([doc["cleaner"], doc["status"], lines]) != case["source"]:
            raise ValueError("document changed or empty")
        selected[i] = dict(status=doc["status"], cleaner=doc["cleaner"], lines=lines)
    return selected


def review(root, config, execute=None):
    raw = (root / "pilot.json").read_bytes()
    if execute is not None and execute != digest(raw):
        raise ValueError("sample checksum mismatch")
    manifest = json.loads(raw)
    path = root / "store.db"
    mode = "ro" if execute is None else "rw"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)) as db:
        db.execute("pragma foreign_keys=on")
        docs = sources(root, manifest, db)
        result = dict(
            sha256=digest(raw),
            revision=manifest["revision"],
            sources=dict(Counter(r["status"] for r in manifest["cases"])),
            eligible=len(docs),
            executed=False,
        )
        if execute is None:
            return result
        if config["dimensions"] <= 0 or any(
            router.amount(config[k]) <= 0
            for k in ("pilot_rub", "daily_rub", "analysis_max_rub", "embedding_max_rub")
        ):
            raise ValueError("unverified limits or dimension")
        if router.probe(path, config)["dimensions"] != config["dimensions"]:
            raise ValueError("unexpected embedding dimension")
        for i, doc in docs.items():
            for op in ("analysis", "embedding"):
                if i in revoked(root / "public/revoked.json") or db.execute(
                    "select hidden from project where id=?", (i,)
                ).fetchone() != (0,):
                    raise ValueError("project withdrawn during pilot")
                value = router.perform(path, config, "pilot", i, doc, op)
                source = key([doc["cleaner"], doc["status"], doc["lines"]])
                dim = config["dimensions"] if op == "embedding" else 0
                metadata = dict(
                    source=source,
                    kind=doc["status"],
                    cleaner=doc["cleaner"],
                    schema="unit-1" if dim else router.SCHEMA,
                    prompt=None if dim else key(router.PROMPT),
                )
                body = router.request_body(op, config[op], doc["lines"])
                with db:
                    db.execute(
                        "insert or ignore into artifact values(?,?,?,?,?,?,?)",
                        (
                            i,
                            "pilot-" + op,
                            key([metadata, body, dim]),
                            config[op],
                            dim,
                            json.dumps(dict(**metadata, value=value)),
                            now(),
                        ),
                    )
        result["executed"] = True
        return result


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--execute", metavar="APPROVED_SAMPLE_SHA256")
    args = cli.parse_args()
    config = tomllib.loads(Path("config/r11.toml").read_text())["router"]
    print(json.dumps(review(args.root, config, args.execute)))
