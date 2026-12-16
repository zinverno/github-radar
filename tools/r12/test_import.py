"""Small offline fixtures only, no real tokens, host registry or provider calls."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools.r11 import router
from tools.r11.acquire import save
from tools.r11.pricing import PRO, REVISED
from tools.r11.publish import key
from tools.r12 import documents, execute, permit, visibility


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for folder in ("flash-docs", "new", "state/public"):
            (self.root / folder).mkdir(parents=True)
        self.raw = [[1, "Search local documents."]]
        self.doc = dict(
            id=1,
            status="author",
            cleaner="demo",
            lines=self.raw,
            source=key(["demo", "author", self.raw]),
            full_hash=key(self.raw),
        )
        save(self.root / "flash-docs/1.json", self.doc)
        save(self.root / "new/raw-1.json", dict(lines=self.raw))
        self.plan = {"1": {"jobs": {"analysis": dict(job="test", maximum=20)}}}
        self.quote = dict(estimate=dict(blocks=[["1"]], vectors=[]))
        self.record = dict(
            prices=REVISED,
            dimensions=4096,
            plan=key(self.plan),
            quote=key(self.quote),
            documents={"1": permit.sha(self.root / "flash-docs/1.json")},
            operation="binary-negative-1",
            quota=20,
            blockSize=150,
            pro=PRO,
            at="yesterday",
        )
        save(self.root / "r12-registration.json", self.record)
        save(self.root / "quote.json", self.quote)
        save(self.root / "state/public/revoked.json", [])

    def test_only_exact_manifest(self):
        def check(ids, op="analysis"):
            return permit.check_block(self.root, self.record, self.plan, ids, op)

        self.assertEqual(check(["1"]), {"test": (1, 20)})
        for ids, op in [
            (["1"], "embedding"),
            (["2"], "analysis"),
            (["1", "1"], "analysis"),
            ([], "analysis"),
        ]:
            with self.assertRaises(ValueError):
                check(ids, op)
        with self.assertRaises(ValueError):
            permit.open_registration(self.root, "foreign")
        save(self.root / "state/public/revoked.json", [1])
        with self.assertRaises(ValueError):
            check(["1"])
        save(self.root / "state/public/revoked.json", [])
        save(self.root / "new/raw-1.json", dict(lines=[[1, "changed"]]))
        with self.assertRaises(ValueError):
            check(["1"])
        save(self.root / "flash-docs/1.json", dict(self.doc, commit="changed"))
        with self.assertRaises(ValueError):
            check(["1"])

    def test_changed_budget_or_queue(self):
        save(self.root / "quote.json", dict(estimate=dict(blocks=[["1"]], vectors=["1"])))
        with self.assertRaises(ValueError):
            permit.check_block(self.root, self.record, self.plan, ["1"], "embedding")
        with self.assertRaises(ValueError):
            permit.check_block(
                self.root, dict(self.record, prices={}), self.plan, ["1"], "analysis"
            )

    def test_no_pro_for_one_item_or_unregistered(self):
        with patch.object(permit.Policy, "__init__", return_value=None):
            with self.assertRaises(ValueError):
                permit.Reviews(self.root, self.record, ["1"], {"1": {}}, {"1": {"packet": []}})
            service = permit.Reviews.__new__(permit.Reviews)
            service.stage = "daily"
            with self.assertRaises(ValueError):
                service.authorize_review(1, {})

    def test_pending_crash_cannot_recharge(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.assertIsNone(router.reserve(db, "key", "initial", 77, REVISED))
        with self.assertRaises(RuntimeError):
            router.reserve(db, "key", "initial", 77, REVISED)
        self.assertEqual(db.execute("select count(*),sum(held) from charges").fetchone(), (1, 77))

    def test_offline_entry_does_not_dispatch(self):
        with (
            patch.object(permit.Policy, "credential", side_effect=AssertionError),
            patch.object(execute.visibility, "check", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            execute.run(self.root, "wrong", write=False)

    def test_work_is_not_web_or_scheduler_code(self):
        for folder in (Path("src/github_radar"), Path("tools/r11")):
            for path in folder.rglob("*.py"):
                self.assertNotIn("tools.r12", path.read_text(), str(path))

    def test_empty_tree_only(self):
        client = Mock()
        client.request.return_value = {
            "sha": "commit",
            "tree": {"sha": "4b825dc642cb6eb9a060e54bf8d69288fbee4904"},
        }
        with patch.object(documents.repair, "repair", side_effect=RuntimeError("GitHub 404")):
            self.assertEqual(
                documents.alternative(client, 1, "commit", None)["reason"], "empty_tree"
            )
            with self.assertRaises(RuntimeError):
                documents.alternative(client, 1, "other", None)

    def test_failed_identity_not_a_public_node(self):
        client = SimpleNamespace(request=lambda *args, **kw: dict(data=dict(nodes=[None])))
        row = dict(id=1, node="a")
        self.assertEqual(visibility.inspect_nodes(client, [row]), [1])
        client.request = lambda *args, **kw: dict(data=dict(nodes=[dict(id="b", databaseId=1)]))
        with self.assertRaises(ValueError):
            visibility.inspect_nodes(client, [row])

    def test_vector_groups_preserve_partial_tail(self):
        ids = list(range(25))
        plan = {i: {"jobs": {"embedding": {"tokens": 100}}} for i in ids}
        self.assertEqual(list(map(len, execute.groups(ids, plan))), [12, 12, 1])
        plan[0]["jobs"]["embedding"]["tokens"] = 8000
        with self.assertRaises(ValueError):
            list(execute.groups(ids, plan))

    def test_receipt_recovery_never_resubmits_or_touches_old_batches(self):
        money = sqlite3.connect(":memory:")
        self.addCleanup(money.close)
        money.execute("create table embedding_batches(batch,generation,jobs,total)")
        money.executemany(
            "insert into embedding_batches values(?,?,?,null)",
            [
                ("old", "abc", '["other"]'),
                ("held", None, '["active"]'),
                (key(["active"]), "owned", '["active"]'),
            ],
        )
        policy = SimpleNamespace(approved={"active"}, credential=lambda: "fake", cfg=REVISED)
        with (
            patch.object(execute.httpx, "Client") as client,
            patch.object(execute.vector_batches, "settle") as settle,
        ):
            execute.reconcile(policy, money)
            settle.assert_called_once_with(
                client.return_value.__enter__.return_value,
                money,
                key(["active"]),
                "owned",
                REVISED["embedding"],
            )
            client.return_value.__enter__.return_value.post.assert_not_called()
