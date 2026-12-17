"""Check Durable admission during real writer contention in the lab SQLite database."""
from contextlib import closing
import sqlite3
import time

from oracles.ledger import executions, query, snapshot
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.common import require

CASE = {
    "id": "durable_admission_writer_busy", "title": "Durable admission fails explicitly under SQLite BUSY",
    "families": ["D10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/main_writer_lock_control.py"],
}


def run(lab):
    lab.attach("worker0")
    before = require(lab.echo("busy-before"), "completed")
    mid = before["message_id"]
    audit_before = query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,))
    assert len(audit_before) == 1
    audit_count = query(lab.db, "SELECT count(*) FROM audit")[0][0]

    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as held:
        held.execute("BEGIN IMMEDIATE")
        locked = time.monotonic_ns()
        try:
            first_busy = competing_writer(lab.db, True)
            rc, reply = lab.cli(*lab.call_args("worker0.echo", "Echo",
                                               {"id": "busy-admission", "mode": "echo"}), timeout=25)
            response = time.monotonic_ns()
            second_busy = competing_writer(lab.db, True)
            assert held.in_transaction
            assert rc != 0 and reply.get("status") == "execution_failed", reply
            data = reply["data"]
            assert reply["policy"] == "durable", reply
            # CLI ingress uses the ledger's initial Durable delivery write.
            # A failed initial write is reported against the proposed Sent state.
            assert data["error"] == "kernel_persistence_failed" and data["persisted"] is False, reply
            assert data["previous_status"] == "sent" and data["execution_outcome"] == "unknown", reply
            assert "database is locked" in data["reason"].lower(), reply
            failed = reply["message_id"]
            assert failed and failed != mid
            assert query(lab.db, "SELECT count(*) FROM audit") == [(audit_count,)]
            assert query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,)) == audit_before
            assert [r["id"] for r in executions(lab.root)] == ["busy-before"]
            assert query(lab.db, "SELECT count(*) FROM messages") == [(0,)]
            assert query(lab.db, "SELECT count(*) FROM kernel_outbox") == [(0,)]
        finally:
            held.execute("ROLLBACK")
            released = time.monotonic_ns()

    after = require(lab.echo("busy-after"), "completed")
    after_id = after["message_id"]
    assert len({mid, failed, after_id}) == 3 and locked < response < released
    assert query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,)) == audit_before
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (after_id,)) == [("completed",)]
    assert query(lab.db, "SELECT count(*) FROM audit") == [(audit_count + 1,)]
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (failed,)) == []
    assert [(r["id"], r["message_id"]) for r in executions(lab.root)] == [
        ("busy-before", mid), ("busy-after", after_id)]
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
    return {"contention": [first_busy, second_busy], "response_under_lock": locked < response < released,
            "wait_seconds": (response - locked) / 1e9, "failed_reply": reply,
            "history_preserved": True, "audit_growth": 1, "executions": 2,
            "failed_executions": 0, "ledger": snap}
