"""Use original training inputs, including their original vectors, for R11.9 risk."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.r11 import dense, local, registry, risk, study
from tools.r11.flash_run import DIM
from tools.r11.pricing import Policy
from tools.r11.unseen import read
from tools.r12.expand import write_once


def passages(root, ids):
    files = {i: root / f"flash-docs/{i}.json" for i in ids}
    local.build(root, root.parent / "local", files)
    write_once(root / "r119-semantic.json", risk.semantic(root))


def neighbors(root, ids):
    old = (root.parent.parent / "r119/data").resolve()
    cfg = Policy(root, revised=True).settings(DIM)
    with (
        TemporaryDirectory(dir=root.parent) as temp,
        closing(sqlite3.connect(root / "state/store.db")) as db,
    ):
        work = Path(temp)
        for folder in ("new", "flash-docs"):
            (work / folder).mkdir(mode=0o700)
        training = set()
        for name in ("r115-labels", "r116-labels"):
            (work / (name + ".json")).symlink_to(old / (name + ".json"))
            training.update(x["id"] for x in read(old, name)["cases"] if x["role"] != "unknown")

        def entries():
            for i in sorted(training | set(ids)):
                src = old if i in training else root.resolve()
                d = study.source(src, i)
                hit = registry.primary(db, i, d, "embedding", cfg)
                if not hit:
                    continue
                (work / f"flash-docs/{i}.json").symlink_to(src / f"flash-docs/{i}.json")
                # The full source may live in repairs/, pinned/ or new/. Verify it before use.
                write_once(work / f"new/raw-{i}.json", dict(lines=study.full(src, d)))
                yield i, hit[0]

        dense.matrix(work / "reranked/indexes", DIM, entries())
        scores = risk.neighbors(work)
        write_once(root / "r119-neighbors.json", scores)
        return len(scores)
