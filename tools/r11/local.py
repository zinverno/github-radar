"""Build the separate multilingual text query index offline, with source-addressed reuse."""

import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import save
from tools.r11.analysis import NAMES
from tools.r11.publish import key
from tools.r11.unseen import read

from github_radar.local_search import MODEL, checksum, encoder


def build(root, folder, files=None):
    import numpy as np

    encode = encoder(folder)
    titles = list(NAMES)
    anchors = encode([" / ".join(NAMES[k]) for k in titles])
    if files is None:
        plan = read(
            root, "current-corpus" if (root / "current-corpus.json").exists() else "flash-corpus"
        )
        files = {int(i): root / f"flash-docs/{i}.json" for i in plan}
    else:
        plan = None
    units = []
    for i, path in sorted(files.items()):
        d = read(path.parent, path.stem)
        if (
            d["id"] != i
            or (plan is not None and d["source"] != plan[str(i)]["source"])
            or key([d["cleaner"], d["status"], d["lines"]]) != d["source"]
        ):
            raise ValueError("unbound source")
        if not d["lines"]:
            continue
        # Prefix of selected substantive lines, independently encoded from the Qwen index.
        text = " ".join(s for _, s in d["lines"] if not s.startswith(("#", "|", "![")))[:1800]
        text = text or d["lines"][0][1]
        units.append((int(i), d["source"], key([MODEL, text]), text))
    rows = {}
    with (
        closing(sqlite3.connect(folder / "cache.db")) as db,
        tempfile.NamedTemporaryFile(dir=folder) as f,
    ):
        db.execute("create table if not exists vectors(k text primary key, v blob)")
        for j in range(0, len(units), 16):
            batch = units[j : j + 16]
            data = {
                k: v
                for _, _, k, _ in batch
                if (v := db.execute("select v from vectors where k=?", (k,)).fetchone())
            }
            missing = {k: text for _, _, k, text in batch if k not in data}
            if missing:
                vectors = encode(list(missing.values()))
                with db:
                    for k, vector in zip(missing, vectors, strict=True):
                        data[k] = (vector.tobytes(),)
                        db.execute("insert into vectors values(?,?)", (k, data[k][0]))
            for i, source, k, _ in batch:
                buf = data[k][0]
                v = np.frombuffer(buf, dtype="<f4")
                if v.shape != (384,) or not np.isclose(np.linalg.norm(v), 1):
                    raise ValueError("bad local vector")
                similarity = anchors @ v
                best = int(similarity.argmax())
                rows[i] = [source, titles[best] if similarity[best] >= 0.35 else None]
                f.write(buf)
            if j % 320 == 0:
                print(j, flush=True)
        f.flush()
        digest = checksum(Path(f.name))
        dest = folder / (digest + ".f32")
        if not dest.exists():
            os.link(f.name, dest)
        if checksum(dest) != digest:
            raise ValueError("local index conflict")
        meta = dict(model=MODEL, rows={str(i): row for i, row in rows.items()}, digest=digest)
        if (folder / "static.safetensors").is_file():
            from tools.r11.passages import build as passages

            meta["passages"] = passages(root, folder, files)
        save(root / "local-index.json", meta)
        print(len(rows), digest)
        return meta


if __name__ == "__main__":
    os.umask(0o077)
    build(Path(sys.argv[1]), Path(sys.argv[2]))
