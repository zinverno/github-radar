"""Build a content-addressed passage index from complete pinned sources, offline."""

import os
import sqlite3
import struct
import tempfile
from contextlib import closing
from pathlib import Path

from tools.r11.publish import key
from tools.r11.reading import HEAD
from tools.r11.unseen import read

from github_radar.local_search import checksum
from github_radar.passages import VERSION, model, unit


def windows(raw, tokenizer):
    """Split at section boundaries and retain the tail of every long line."""
    block = []
    first = 0
    for (n, line), encoded in zip(
        raw, tokenizer.encode_batch([s for _, s in raw], add_special_tokens=False), strict=True
    ):
        parts = encoded.ids
        if not parts:
            continue
        if block and (HEAD.search(line) or len(block) + len(parts) > 96):
            yield first, block
            block = []
        for j in range(0, len(parts), 96):
            if not block:
                first = n
            block.extend(parts[j : j + 96])
            if len(block) == 96:
                yield first, block
                block = []
    if block:
        yield first, block


def full(root, doc):
    for name in ("repairs", "pinned", "new/raw-"):
        path = root / (name + ("" if name.endswith("-") else "/") + str(doc["id"]) + ".json")
        if not path.is_file():
            continue
        source = read(path.parent, path.stem)
        if all(doc.get(k) == source.get(k) for k in ("id", "commit", "blob", "source_hash")):
            if key(source["lines"]) == doc["full_hash"]:
                return source["lines"]
    raise ValueError("complete pinned source required")


def build(root, folder, files):
    import numpy as np

    tokenizer, table = model(folder)
    count = hits = 0
    with (
        closing(sqlite3.connect(folder / "passages.db")) as db,
        tempfile.NamedTemporaryFile(dir=folder) as out,
    ):
        db.execute("create table if not exists segments(k text primary key, v blob, digest text)")
        for i, path in sorted(files.items()):
            doc = read(path.parent, path.stem)
            if not doc["lines"]:
                continue
            if doc["id"] != i or doc["source"] != key(
                [doc["cleaner"], doc["status"], doc["lines"]]
            ):
                raise ValueError("unbound source")
            cache = key([VERSION, i, doc["full_hash"]])
            row = db.execute("select v,digest from segments where k=?", (cache,)).fetchone()
            if row:
                buf, digest = row
                if key([cache, buf.hex()]) != digest:
                    raise ValueError("changed passage cache")
                hits += 1
            else:
                raw = full(root, doc)
                buf = b"".join(
                    struct.pack("<qi", i, n)
                    + np.rint(unit(tokens, table) * 127).astype("i1").tobytes()
                    for n, tokens in windows(raw, tokenizer)
                )
                if not buf:
                    raise ValueError("empty passage index")
                db.execute(
                    "insert into segments values(?,?,?)", (cache, buf, key([cache, buf.hex()]))
                )
            out.write(buf)
            count += 1
            if count % 128 == 0:
                db.commit()
                print("indexed", count, hits, flush=True)
        db.commit()
        out.flush()
        digest = checksum(Path(out.name))
        dest = folder / (digest + ".parts")
        if not dest.exists():
            os.link(out.name, dest)
        if checksum(dest) != digest:
            raise ValueError("invalid passage index")
        print("passages", count, hits, dest.stat().st_size, flush=True)
        return dict(model=VERSION, digest=digest, count=dest.stat().st_size // 268)
