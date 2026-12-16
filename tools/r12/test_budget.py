"""Private ledger fixtures use fake receipt IDs and never invoke a provider."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tools.r12.budget import estimate


def operation(i):
    return {
        "jobs": {
            "analysis": {"job": f"a{i}", "maximum": 90_000},
            "embedding": {"job": f"v{i}", "maximum": 6_000},
        }
    }


class Budget(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "charges.sqlite"
        with closing(sqlite3.connect(self.ledger)) as db, db:
            db.execute("create table charges(job text, phase text, held, cost, status text)")
            db.executemany(
                "insert into charges values(?,?,?,?,?)",
                [
                    ("a1", "initial", 90_000, 61_000, "ok"),
                    ("v1", "vectors", 6_000, None, "uncertain"),
                    ("a2", "initial", 90_000, 60_000, "invalid"),
                ],
            )

    def test_exact_costs_partial_cache_and_hold(self):
        plan = {str(i): operation(i) for i in range(1, 161)}
        plan["161"] = {"jobs": {}}
        before = self.ledger.read_bytes()
        result = estimate(plan, list(range(1, 162)), self.ledger)
        self.assertEqual(result["spentAndHeld"], 127000)
        self.assertEqual(result["counts"]["analysis-blocked"], 1)
        self.assertEqual(result["counts"]["analysis-settled"], 1)
        self.assertEqual(result["counts"]["embedding-blocked"], 1)
        self.assertEqual(result["counts"]["empty"], 1)
        self.assertEqual(result["reviewLimit"], 21)
        self.assertEqual(result["maximum"], 158 * 90000 + 159 * 6000 + 21 * 200595)
        self.assertEqual(result["vectorsRemaining"], 50_000_000 - 160 * 6000)
        self.assertEqual(result["remaining"], 1_000_000_000 - 127000 - result["maximum"])
        self.assertEqual(result, estimate(dict(reversed(plan.items())), range(1, 162), self.ledger))
        self.assertTrue(result["withinLimits"])
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_quota_scale(self):
        ids = range(3, 4003)
        result = estimate({str(i): operation(i) for i in ids}, ids, self.ledger)
        self.assertEqual(len(result["blocks"]), 27)
        self.assertEqual(result["reviewLimit"], 533)

    def test_invalid_or_duplicate_jobs(self):
        for plan, ids in (
            ({"1": operation(1)}, [1, 1]),
            ({"1": operation(1), "2": operation(1)}, [1, 2]),
            ({"1": operation(1)}, [1, 2]),
        ):
            with self.assertRaises(ValueError):
                estimate(plan, ids, self.ledger)

    def test_lifetime_and_vector_limits(self):
        for op, over in (("analysis", 1_000_000_000), ("embedding", 50_000_000)):
            record = operation(3)
            record["jobs"][op]["maximum"] = over
            self.assertFalse(estimate({"3": record}, [3], self.ledger)["withinLimits"])

    def test_cannot_create_empty_ledger(self):
        missing = self.ledger.with_name("missing.db")
        with self.assertRaises(sqlite3.OperationalError):
            estimate({"1": operation(1)}, [1], missing)
        self.assertFalse(missing.exists())
