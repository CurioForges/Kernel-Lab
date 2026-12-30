"""Retry the same independently witnessed startup recovery after distinct SQL faults."""
import sqlite3
import time
from contextlib import closing

from oracles.ledger import executions, query
from oracles.recovery import recovered, unchanged
from scenarios.common import require
from scenarios.recovery_fixture import crash_started, rejected_start, state
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "recovery_successive_startup_failures",
    "title": "The same interrupted delivery survives two rejected recovery attempts",
    "families": ["M07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "oracles/ledger.py", "oracles/recovery.py",
                "scenarios/terminal_delete_fixture.py", "oracles/transaction_fault.py"],
}
FAULTS = (
    ("lab_recovery_insert_retry", "BEFORE INSERT ON audit", "NEW.message_id"),
    ("lab_recovery_delete_retry", "BEFORE DELETE ON kernel_outbox", "OLD.delivery_id"),
)
RESTORE_LIMIT_SECONDS = 45


def run(lab):
    timeline = []
    start = time.monotonic()
    def mark(event, **fields):
        timeline.append({"event": event, "seconds": time.monotonic() - start, **fields})
        lab.save(lab.root / "recovery-timeline.json", timeline)

    mid, pending = crash_started(lab, terminate=abort_owned_kernel)
    assert lab.p is None or lab.p.poll() is not None
    before = state(lab.db, mid)
    assert len(before["live"]) == 1 and before["live"][0][0] == "started"
    assert before["outbox"] == [pending] and not before["audit"]
    initial_execution = executions(lab.root)
    assert [r["message_id"] for r in initial_execution] == [mid]
    mark("owned_kernel_exit", message_id=mid)

    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        for marker, target, field in FAULTS:
            # SQLite triggers cannot bind parameters. Store the exact real delivery
            # ID with a binding and reference that one-row fixture from the trigger.
            conn.execute("CREATE TABLE lab_recovery_retry_target(id TEXT NOT NULL)")
            conn.execute("INSERT INTO lab_recovery_retry_target VALUES(?)", (mid,))
            conn.execute(f"""CREATE TRIGGER {marker} {target}
                             WHEN {field} = (SELECT id FROM lab_recovery_retry_target)
                             BEGIN SELECT RAISE(ABORT, '{marker}'); END""")
            conn.commit()
            mark("armed", marker=marker)
            try:
                attempt = rejected_start(lab, marker)
                unchanged(before, state(lab.db, mid))
                assert executions(lab.root) == initial_execution
                assert query(lab.db, "PRAGMA integrity_check") == [("ok",)]
                mark("rejected_no_partial_state", marker=marker, exit=attempt["exit"])
            finally:
                conn.execute(f"DROP TRIGGER {marker}")
                conn.execute("DROP TABLE lab_recovery_retry_target")
                conn.commit()
            mark("disarmed", marker=marker)

    restored = time.monotonic()
    lab.start()
    # Check recovery before starting a fresh business process.
    after = state(lab.db, mid)
    recovered(after, executions(lab.root), mid)
    mark("recovery_committed", message_id=mid)
    lab.attach("worker0", "restored")
    fresh = require(lab.echo("fresh-after-successive-failures"), "completed")["message_id"]
    assert fresh != mid and state(lab.db, mid) == after
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (fresh,)) == [("completed",)]
    assert [r["message_id"] for r in executions(lab.root)] == [mid, fresh]
    assert query(lab.db, "SELECT count(*) FROM kernel_outbox") == [(0,)]
    elapsed = time.monotonic() - restored
    assert elapsed < RESTORE_LIMIT_SECONDS, elapsed
    mark("new_business_completed", message_id=fresh)
    return {"original_id": mid, "fresh_id": fresh, "timeline": timeline,
            "restore_elapsed_seconds": elapsed, "restore_limit_seconds": RESTORE_LIMIT_SECONDS}
