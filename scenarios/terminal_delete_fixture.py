"""Exercise statement aborts during live terminal commit on an isolated ledger."""
import json
import sqlite3
import sys
from contextlib import closing

from oracles.ledger import executions, query, snapshot
from oracles.recovery import recovered
from oracles.transaction_fault import check_terminal
from scenarios.common import require
from scenarios.recovery_fixture import state

CUTPOINTS = {
    "messages": ("OLD.target = 'worker0.echo' AND OLD.status = 'started'",
                 "lab_terminal_messages_delete_abort"),
    # The successful baseline is drained; no other business request is in flight.
    "kernel_outbox": ("OLD.delivery_id IS NOT NULL", "lab_terminal_outbox_delete_abort"),
}


def abort_owned_kernel(lab, reason):
    """Terminate this test's kernel only; do not equate native exit mechanisms."""
    if sys.platform != "win32":
        lab.kill(reason)
        return "SIGKILL"
    proc = lab.p
    if proc is None or proc.poll() is not None:
        raise RuntimeError("isolated test kernel is not running")
    proc.kill()  # Windows implementation is TerminateProcess on this owned handle.
    code = proc.wait(timeout=15)
    if code != 1:
        raise RuntimeError(f"expected TerminateProcess exit 1, got {code}")
    lab.save(lab.root / "windows-terminal-abort.json",
             {"kind": "TerminateProcess", "pid": proc.pid, "exit": code, "reason": reason})
    return "TerminateProcess"


def check_live_rollback(record):
    assert len(record["live"]) == 1 and record["live"][0][0] == "started", record
    assert not record["audit"] and len(record["outbox"]) == 1, record


def run_delete_abort(lab, table):
    predicate, marker = CUTPOINTS[table]
    lab.attach("worker0")
    baseline = require(lab.echo("before-fault"), "completed")["message_id"]
    baseline_ledger = snapshot(lab.db)
    assert baseline_ledger['live'] == baseline_ledger['outbox'] == 0, baseline_ledger

    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        # Interpolated components are fixed in CUTPOINTS, never external input.
        conn.execute(f"CREATE TRIGGER {marker} BEFORE DELETE ON {table} WHEN {predicate} "
                     f"BEGIN SELECT RAISE(ABORT, '{marker}'); END")
        conn.commit()
        try:
            rc, reply = lab.echo("faulted-terminal")
            seen = [r for r in executions(lab.root) if r["id"] == "faulted-terminal"]
            record = state(lab.db, seen[0]["message_id"]) if len(seen) == 1 else None
            summary = None if record is None else {
                "live_status": [row[0] for row in record["live"]],
                "audit_status": [row[0] for row in record["audit"]],
                "outbox_rows": len(record["outbox"]),
            }
            lab.save(lab.root / "terminal-delete-checks.json",
                     {"cutpoint": table, "marker": marker, "returncode": rc,
                      "reply": reply, "executions": seen, "before_restart": summary})
            check_terminal(reply, seen, sum(s == "completed" for s in (summary or {}).get("audit_status", [])), marker)
            assert rc != 0, rc
            mid = seen[0]["message_id"]
            assert reply["message_id"] == mid != baseline, reply
            check_live_rollback(record)
            diagnostic = reply.get('data', {})
            assert diagnostic.get('error') == 'kernel_persistence_failed', reply
            assert diagnostic.get('execution_outcome') == 'unknown', reply
            assert diagnostic.get('persisted') is False, reply
            assert diagnostic.get('previous_status') == 'completed', reply
        finally:
            conn.execute(f"DROP TRIGGER {marker}")
            conn.commit()

    termination = abort_owned_kernel(lab, "recover after verified live terminal DELETE abort")
    lab.start()
    lab.attach("worker0", "restarted")
    require(lab.echo("after-fault"), "completed")
    after = state(lab.db, mid)
    recovered(after, executions(lab.root), mid)
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (baseline,)) == [("completed",)]
    assert [r["id"] for r in executions(lab.root)] == ["before-fault", "faulted-terminal", "after-fault"]
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0, ledger
    assert not ledger["duplicate_terminal"], ledger
    return {"cutpoint": f"live terminal DELETE FROM {table}", "marker": marker,
            "message_id": mid, "before_restart": summary, "recovery": json.loads(after["audit"][0][1]),
            "ledger": ledger, "host_termination": termination}
