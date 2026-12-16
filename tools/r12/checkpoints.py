"""Consolidate this capture's previously refreshed GraphQL batches without re-fetching them."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from tools.r11.acquire import Capture, digest
from tools.r12.expand import BASE, SIZE, identity, read, write_once


def checked(folder, candidates, since):
    known = {}
    for path in sorted(folder.glob("*.json")):
        if len(path.stem) != 64:
            continue
        rec = read(path)
        key = rec["key"]
        if digest(json.dumps(key, sort_keys=True).encode()) != path.stem or key[0] != "refresh":
            raise ValueError("foreign refresh checkpoint")
        if digest(json.dumps(rec["data"], sort_keys=True).encode()) != rec["sha"]:
            raise ValueError("corrupt refresh checkpoint")
        for node, row in zip(key[1], rec["data"], strict=True):
            i = row["id"]
            if i not in candidates:
                continue
            if node != candidates[i]["node"] or row.get("node", node) != node:
                raise ValueError("changed GitHub identity")
            if row["observed"] < since or row["observed"] > datetime.now(UTC).isoformat():
                raise ValueError("observation outside capture")
            if i in known and known[i] != row:
                raise ValueError("conflicting observation")
            known[i] = row
    return known


def refresh(out, candidates, folders):
    lookup = identity(candidates)
    pin = read(out / "capture.json")
    if pin["base"] != BASE or pin["size"] != SIZE:
        raise ValueError("unexpected capture")
    with (out / "a/calls.jsonl").open() as stream:
        since = json.loads(next(stream))["time"]
    known = {}
    for name in folders:
        if not name.isidentifier():
            raise ValueError("invalid batch folder")
        part = checked(out / name, lookup, since)
        if known.keys() & part.keys():
            raise ValueError("overlapping refresh")
        known.update(part)
    todo = [r for r in candidates if r["id"] not in known]
    write_once(
        out / "refresh-plan.json",
        dict(
            reused=digest(json.dumps(known, sort_keys=True).encode()), todo=[r["id"] for r in todo]
        ),
    )

    def shard(j):
        client = Capture(out / f"visibility-{j}", search=0, reads=200)
        with client.client:
            return client.refresh(todo[j::3])

    with ThreadPoolExecutor(3) as pool:
        for chunk in pool.map(shard, range(3)):
            known.update({x["id"]: x for x in chunk})
    return [known[c["id"]] for c in candidates]
