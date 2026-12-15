"""A deferred foreign-key fault reaches SQLite COMMIT, not the DELETE statement."""
import sqlite3
from contextlib import closing

from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "terminal_deferred_commit_failure", "title": "Terminal SQLite COMMIT failure rolls back both deletes and the audit",
    "families": ["D06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py"],
}


def run(lab):
    lab.attach("worker0")
    baseline = require(lab.echo("before-commit-fault"), "completed")["message_id"]
    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript("""
            CREATE TABLE lab_parent(id INTEGER PRIMARY KEY);
            CREATE TABLE lab_deferred_child(id INTEGER PRIMARY KEY,
                FOREIGN KEY (id) REFERENCES lab_parent(id) DEFERRABLE INITIALLY DEFERRED);
        """)
        # Calibrate with the same schema: the INSERT itself must succeed; only
        # COMMIT fails. The rollback on this independent connection changes no product rows.
        conn.execute("BEGIN")
        try:
            conn.execute("INSERT INTO lab_deferred_child VALUES (1)")
            try:
                conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                assert exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY
            else:
                raise AssertionError("fixture defect: deferred violation did not fail on COMMIT")
        finally:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        conn.execute("""
            CREATE TRIGGER lab_terminal_deferred_fail AFTER DELETE ON messages
            WHEN OLD.target='worker0.echo' AND OLD.status='started'
            BEGIN INSERT INTO lab_deferred_child VALUES (1); END
        """)
        try:
            rc, reply = lab.echo("deferred-fault")
            seen = [r for r in executions(lab.root) if r["id"] == "deferred-fault"]
            assert len(seen) == 1, seen
            mid = seen[0]["message_id"]
            assert mid != baseline and reply.get("message_id") == mid
            record = state(lab.db, mid)
            fault_child = conn.execute("SELECT id FROM lab_deferred_child").fetchall()
            lab.save(lab.root / "deferred-terminal-checks.json", {"reply": reply, "private_ledger": record,
                                                                  "test_child_rows": fault_child})
            if reply.get("status") == "completed" and fault_child == [(1,)]:
                raise RuntimeError("kernel connection did not enforce this test FK; COMMIT fault was not injected")
            assert rc != 0 and reply["status"] == "execution_failed", reply
            data = reply["data"]
            assert data.get("error") == "kernel_persistence_failed", data
            assert "FOREIGN KEY constraint failed" in data.get("reason", ""), data
            assert data.get("execution_outcome") == "unknown" and data.get("persisted") is False, data
            assert data.get("previous_status") == "completed", data
            assert not fault_child, fault_child
            assert [row[0] for row in record["live"]] == ["started"], record
            assert len(record["outbox"]) == 1 and not record["audit"], record
        finally:
            conn.executescript("DROP TRIGGER lab_terminal_deferred_fail; DROP TABLE lab_deferred_child; DROP TABLE lab_parent;")

    fresh = require(lab.echo("healthy-after-commit-fault"), "completed")["message_id"]
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (baseline,)) == [("completed",)]
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (fresh,)) == [("completed",)]
    assert state(lab.db, mid) == record
    assert [r["id"] for r in executions(lab.root)] == [
        "before-commit-fault", "deferred-fault", "healthy-after-commit-fault"]
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"]
    return {"fault_cutpoint": "SQLite COMMIT (DEFERRABLE INITIALLY DEFERRED)",
            "started_and_outbox_preserved": True, "terminal_not_published": True,
            "same_instance_followup_completed": True, "business_execution_count": 1}
