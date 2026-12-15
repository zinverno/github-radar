"""One pilot experiment. Compare selected README to two contiguous section groups."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import save
from tools.r11.batch import verify_visibility
from tools.r11.plan import binding, operations, read_doc
from tools.r11.pricing import Policy
from tools.r11.publish import key, revoked
from tools.r11.registry import lookup


def split(d):
    lines = d["lines"]
    starts = [j for j, (n, _) in enumerate(lines) if j and n in d["sections"]]
    if not starts:
        return []
    middle = min(starts, key=lambda j: abs(2 * j - len(lines)))
    if not len(lines) // 4 <= middle <= 3 * len(lines) // 4:
        return []
    return [
        dict(d, lines=v, source=key([d["cleaner"], d["status"], v]))
        for v in (lines[:middle], lines[middle:])
    ]


def compare(root, original, execute):
    import numpy as np

    policy = Policy(root)
    probe = json.loads((root / "probe.json").read_bytes())
    if probe["binding"] != binding():
        raise ValueError("unverified dimensions")
    cfg = policy.settings(probe["dimensions"])
    ids = json.loads((root / "pilot.json").read_bytes())["ids"]
    rows = {r["id"]: r for r in json.loads((original / "union.json").read_bytes())}
    docs = {i: read_doc(root, i) for i in ids}
    chosen = [
        i
        for i in sorted(ids)
        if docs[i].get("partial") and docs[i]["status"] == "author" and split(docs[i])
    ][:8]
    jobs = {
        i: [operations(i, d, cfg, policy.count)["embedding"] for d in split(docs[i])]
        for i in chosen
    }
    sha = key([jobs, probe["dimensions"]])
    print(sha, sum(row["maximum"] for pair in jobs.values() for row in pair), flush=True)
    if not execute:
        return
    if execute != sha or len(jobs) != 8:
        raise ValueError("section manifest mismatch")
    policy.approved = {item["job"] for pair in jobs.values() for item in pair}
    with closing(sqlite3.connect(root / "state/store.db")) as db:
        visible = verify_visibility(root, original, [rows[i] for i in chosen], db)
        if visible != set(chosen):
            raise ValueError("withdrawn")
        vec = {i: lookup(db, i, d, "embedding", cfg)[0] for i, d in docs.items() if d["lines"]}
        matrix = np.array(list(vec.values()))

        def top(i, x):
            return [
                j for score, j in sorted(zip(matrix @ x, vec, strict=True), reverse=True) if i != j
            ][:5]

        pairs = []
        for i in chosen:
            parts = []
            for d in split(docs[i]):
                if any(
                    i in revoked(base / "public/revoked.json")
                    for base in (original, root / "state")
                ):
                    raise ValueError("withdrawn")
                parts.append(router.perform(policy.path, cfg, "pilot", i, d, "embedding"))
            avg = np.mean(parts, axis=0)
            avg /= np.linalg.norm(avg)
            a, b = top(i, vec[i]), top(i, avg)
            pairs.append(
                dict(
                    id=i,
                    cosine=float(avg @ vec[i]),
                    overlap=len(set(a) & set(b)),
                    single=a,
                    sections=b,
                )
            )
    save(root / "sections.json", dict(manifest=sha, pairs=pairs))
    print(np.mean([x["cosine"] for x in pairs]), sum(x["overlap"] for x in pairs))


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("original", type=Path)
    cli.add_argument("--execute")
    args = cli.parse_args()
    compare(args.root, args.original, args.execute)
