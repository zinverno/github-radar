"""Fresh read-only GitHub visibility pass before funding or serving the loopback copy."""

import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import Capture, now, save
from tools.r11.publish import key, withdrawals
from tools.r11.unseen import read
from tools.r11.vectors import VISIBILITY
from tools.r12 import documents, expand, prepare


def inspect_nodes(client, rows):
    ids = [r["node"] for r in rows]
    response = documents.retry(
        client.request, "/graphql", json=dict(query=VISIBILITY, variables=dict(ids=ids))
    )
    if any(e.get("type") != "NOT_FOUND" for e in response.get("errors", [])):
        raise ValueError("partial visibility")
    denied = []
    for row, current in zip(rows, response["data"]["nodes"], strict=True):
        if current and (current["id"], current["databaseId"]) != (row["node"], row["id"]):
            raise ValueError("unexpected identity")
        if (
            not current
            or current["visibility"] != "PUBLIC"
            or current["isDisabled"]
            or current["isFork"]
        ):
            denied.append(row["id"])
    return denied


def boundary(rank, denied, selection):
    order = expand.leaders(rank, {x["id"]: dict(x, commit=None) for x in rank["rows"]}, denied)
    summary = selection["summary"]
    if (
        [x["id"] for x in order[: expand.SIZE]] != selection["a"]
        or order[expand.SIZE - 1]["stars"] != summary["cut"]
        or order[expand.SIZE]["stars"] != summary["next"]
        or [x["id"] for x in order if x["stars"] == summary["cut"]] != summary["witness"]
    ):
        raise ValueError("invalid ranking cutoff")
    return order[expand.SIZE]


def check(root, tag):
    folder = root.parent / "capture"
    membership, rows = prepare.membership(folder)
    rank = read(folder, "a/top")
    selection = read(folder, "selection")
    denied = set(read(root, "state/public/revoked"))
    extra = boundary(rank, denied, selection)
    cases = list(
        expand.identity(
            [
                *rows.values(),
                extra,
                *[x for x in rank["rows"] if x["id"] in selection["summary"]["witness"]],
            ]
        ).values()
    )
    start = now()
    with tempfile.TemporaryDirectory(dir=root) as work:

        def shard(index):
            api = Capture(Path(work) / str(index), 0, 100)
            blocked = set()
            with api.client:
                for j in range(index * 80, len(cases), 80 * 3):
                    blocked.update(inspect_nodes(api, cases[j : j + 80]))
            return blocked

        with ThreadPoolExecutor(3) as pool:
            missing = set.union(*pool.map(shard, range(3)))
        if missing:
            api = Capture(Path(work) / "again", 0, 100)
            with api.client:
                missing = set(inspect_nodes(api, [x for x in cases if x["id"] in missing]))
            if missing:
                with closing(sqlite3.connect(root / "state/store.db")) as db:
                    with db:
                        db.executemany(
                            "update project set hidden=1 where id=?", [(i,) for i in missing]
                        )
                    withdrawals(root / "state/public", db)
                save(root / (tag + "-unavailable.json"), sorted(missing))
                raise ValueError("withdrawal requires a new membership")
    if set(read(root, "state/public/revoked")) & rows.keys():
        raise ValueError("revoked member")
    result = dict(
        start=start,
        end=now(),
        membership=key(membership),
        members=len(rows),
        checked=len(cases),
        cut=selection["summary"]["cut"],
        next=extra["stars"],
        ids=key(sorted(rows)),
    )
    save(root / (tag + ".json"), result)
    print(tag, result, flush=True)
