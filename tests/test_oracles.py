"""Mutation checks for the initial independent oracle, not kernel tests."""
from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from oracles.ledger import check_load


class OracleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "test.db"
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.executescript("CREATE TABLE audit(message_id TEXT,message_type TEXT,status TEXT);"
                               "CREATE TABLE messages(message_id TEXT); CREATE TABLE kernel_outbox(delivery_id TEXT);")
            conn.execute("INSERT INTO audit VALUES('m1','Echo','completed')")
        self.worker = self.root / "worker0-executions.jsonl"
        self.client = self.root / "driver-receipts.jsonl"
        self.execution = {"id": "load-0", "role": "worker0", "message_id": "m1"}
        self.receipt = {"id": "load-0", "receipt": {"status": "completed", "message_id": "m1", "data": {"id": "load-0", "role": "worker0"}}}
        self.write(self.worker, self.execution)
        self.write(self.client, self.receipt)

    def write(self, path, *rows):
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))

    def test_valid_evidence(self):
        self.assertEqual(check_load(self.root, self.db, 1)["messages"], 1)

    def test_duplicate_execution(self):
        self.write(self.worker, self.execution, self.execution)
        with self.assertRaises(AssertionError):
            check_load(self.root, self.db, 1)

    def test_wrong_route(self):
        self.write(self.worker, dict(self.execution, role="worker1"))
        with self.assertRaises(AssertionError):
            check_load(self.root, self.db, 1)

    def test_receipt_id_mismatch(self):
        self.receipt["receipt"]["message_id"] = "wrong"
        self.write(self.client, self.receipt)
        with self.assertRaises(AssertionError):
            check_load(self.root, self.db, 1)

    def test_duplicate_audit(self):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO audit VALUES('m1','Echo','completed')")
        with self.assertRaises(AssertionError):
            check_load(self.root, self.db, 1)

    def test_stale_outbox(self):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO kernel_outbox VALUES('m1')")
        with self.assertRaises(AssertionError):
            check_load(self.root, self.db, 1)


if __name__ == "__main__":
    unittest.main()
