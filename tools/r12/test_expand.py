"""Offline R12 checks. Synthetic GitHub records, no token, provider or local ledger."""

import tempfile
import unittest
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from unittest.mock import patch

from tools.r11.acquire import Capture, digest, save
from tools.r12 import expand

END = date(2026, 12, 16)


def row(i):
    return dict(
        id=i,
        node=f"node-{i}",
        name=f"org/repo-{i}",
        stars=max(10, (7201 - i) // 2),
        language="Python",
        created="2026-02-01",
        pushed="2026-12-01",
        tags=["web"],
        archived=False,
        disabled=False,
        commit=f"commit-{i}",
    )


def ranking():
    rows = [row(i) for i in range(1, 5021)]
    return dict(
        size=5000,
        rows=rows,
        end=str(END),
        cut=1100,
        floor=1000,
        tie=[5000, 5001],
        gaps=[],
    )


def make_base(root):
    live = root / "reranked/public"
    live.mkdir(parents=True)
    (root / "state/public").mkdir(parents=True)
    (root / "replacement").mkdir()
    save(root / "state/public/revoked.json", [12000])
    save(live / "revoked.json", [12000])
    a = list(range(1, 3001))
    b = list(range(1, 216)) + list(range(6001, 8786))
    rows = {i: dict(id=i, a=None, b=None) for i in set(a + b)}
    for group, ids in (("a", a), ("b", b)):
        for index, i in enumerate(ids, 1):
            rows[i][group] = index
    data = dict(
        version=expand.BASE, summary=dict(preview=True, rules="r11.9"), records=list(rows.values())
    )
    path = live / (expand.BASE + ".json")
    save(path, data)
    save(live / "preview.json", dict(version=expand.BASE, sha256=digest(path.read_bytes())))
    save(root / "replacement/union.json", [row(i) for i in rows])


class LocalCapture:
    def __init__(self, path):
        self.path = path
        path.mkdir(exist_ok=True, parents=True)

    def top(self, end, size):
        assert end == END and size == 5000
        save(self.path / "top.json", ranking())

    def reserve(self, end):
        save(self.path / "reserve.json", [row(i) for i in range(8800, 10830)] + [row(12000)])

    def refresh(self, candidates):
        assert all(r["id"] != 12000 for r in candidates)
        return [r if r["id"] != 8000 else {"id": 8000, "hidden": True} for r in candidates]


@contextmanager
def local(path, **kwargs):
    yield LocalCapture(path)


class Expansion(unittest.TestCase):
    def test_full_size_snapshot_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(expand, "client", local):
            src, dst = Path(tmp) / "old", Path(tmp) / "new"
            dst.mkdir()
            make_base(src)

            def hashes(folder):
                return {p: digest(p.read_bytes()) for p in folder.rglob("*.json")}

            before = hashes(src)
            expand.run(src, dst, END)
            first = hashes(dst)
            sel = expand.read(dst / "selection.json")
            a, b = map(set, (sel["a"], sel["b"]))
            self.assertEqual(len(a), 5000)
            self.assertEqual(len(b), 5000)
            self.assertEqual(sel["a"], list(range(1, 5001)))
            self.assertEqual(sel["summary"]["core"], 2999)
            self.assertEqual(sel["summary"]["union"], 10000 - len(a & b))
            self.assertEqual(sel["summary"]["witness"], [5000, 5001])
            self.assertFalse((a | b) & {8000, 12000})
            self.assertEqual({r["id"] for r in expand.read(dst / "union.json")}, a | b)
            delta = expand.read(dst / "delta.json")
            self.assertEqual(delta["b"]["exited"], [8000])
            self.assertEqual(len(delta["b"]["entered"]), 2001)
            self.assertEqual(len(delta["newIds"]), len(a | b) - 5784)
            self.assertEqual(len(delta["newIds"]), len(set(delta["newIds"])))
            expand.run(src, dst, END)
            self.assertEqual(first, hashes(dst))
            self.assertEqual(before, hashes(src))
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                expand.run(src, dst, date(2026, 12, 15))

    def test_real_top_cutoff(self):
        cap = object.__new__(Capture)
        cap.gaps = []
        data = ranking()["rows"]
        with tempfile.TemporaryDirectory() as tmp:
            cap.root = Path(tmp)

            def search(phase, query, **kwargs):
                return (5500 if query.endswith(">=1024") else 2500, False, [])

            def sweep(phase, *args):
                return data[4999:5001] if phase == "tie" else data

            cap.search, cap.sweep = search, sweep
            cap.top(END, 5000)
            top = expand.read(cap.root / "top.json")
            self.assertEqual(top["tie"], [5000, 5001])
            self.assertEqual(top["cut"], 1100)
            self.assertEqual(top["size"], 5000)

    def test_hidden_leaders_require_new_witness(self):
        rank = ranking()
        fresh = expand.identity(rank["rows"])
        seen = expand.leaders(rank, fresh, {1, 2})
        self.assertEqual(seen[4999]["id"], 5002)
        with self.assertRaisesRegex(ValueError, "tie changed"):
            expand.build({"a": [], "b": []}, rank, fresh, {1, 2}, rank["tie"])

    def test_full_ten_thousand_union(self):
        rank = ranking()
        for r in rank["rows"]:
            r["archived"] = True
        old = {"a": list(range(1, 3001)), "b": list(range(6001, 9001))}
        pool = rank["rows"] + [row(i) for i in range(6001, 11001)]
        selection, rows, delta = expand.build(old, rank, expand.identity(pool), set(), rank["tie"])
        self.assertEqual(len(rows), 10000)
        self.assertFalse(set(selection["a"]) & set(selection["b"]))
        self.assertEqual(len(delta["newIds"]), 4000)

    def test_bad_rank_and_reserve(self):
        rank = ranking()
        fresh = expand.identity(rank["rows"])
        for bad in (
            dict(rank, size=3000),
            dict(rank, rows=rank["rows"][:5000]),
            dict(rank, tie=[5000]),
            dict(rank, rows=[rank["rows"][1]] + rank["rows"][1:]),
        ):
            with self.assertRaises(ValueError):
                expand.leaders(bad, fresh, set())
        with self.assertRaisesRegex(ValueError, "5001"):
            expand.leaders(rank, fresh, set(range(1, 21)))

    def test_changed_node(self):
        with self.assertRaises(ValueError):
            expand.identity([row(1), dict(row(1), node="another")])
        with self.assertRaises(ValueError):
            expand.identity([row(1), dict(row(2), node="node-1")])

    def test_modified_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "data.json"
            expand.write_once(p, {1: "true"})
            expand.write_once(p, {1: "true"})
            with self.assertRaises(ValueError):
                expand.write_once(p, {1: "changed"})


if __name__ == "__main__":
    unittest.main()
