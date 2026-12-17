"""Inject a statement abort before a durable stage advances in a test ledger."""
import json
import sqlite3
import time
from contextlib import closing

from oracles.ledger import executions, snapshot
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel

PREVIOUS = {"received": "sent", "started": "received"}


def check_failure(stage, marker, rc, reply, record):
    diagnostic = reply.get("data") or {}
    # A normal terminal success is a decisive failure even without a diagnostic.
    assert reply.get("status") != "completed", reply
    if marker not in str(diagnostic.get("reason", "")):
        raise RuntimeError("expected stage-update trigger was not observed")
    assert rc != 0 and reply.get("status") == "execution_failed", reply
    assert diagnostic.get("error") == "kernel_persistence_failed", reply
    assert diagnostic.get("previous_status") == stage, reply
    assert diagnostic.get("execution_outcome") == "unknown" and diagnostic.get("persisted") is False, reply
    assert [row[0] for row in record["live"]] == [PREVIOUS[stage]], record
    assert not record["audit"] and len(record["outbox"]) == 1, record


def run_stage_abort(lab, stage):
    previous = PREVIOUS[stage]
    marker = f"lab_{stage}_update_abort"
    lab.attach("worker0")
    baseline = require(lab.echo("before-stage-fault"), "completed")["message_id"]

    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        # Stage and predecessor are chosen only from PREVIOUS.
        conn.execute(f"""
            CREATE TRIGGER {marker} BEFORE UPDATE OF status ON messages
            WHEN OLD.target = 'worker0.echo' AND OLD.status = '{previous}' AND NEW.status = '{stage}'
            BEGIN SELECT RAISE(ABORT, '{marker}'); END
        """)
        conn.commit()
        try:
            rc, reply = lab.echo("stage-fault")
            mid = reply.get("message_id")
            record = state(lab.db, mid)
            before = {"live": [r[0] for r in record["live"]],
                      "audit": [r[0] for r in record["audit"]], "outbox": len(record["outbox"])}
            lab.save(lab.root / "stage-update-checks.json",
                     {"cutpoint": stage, "marker": marker, "returncode": rc, "reply": reply, "ledger": before})
            check_failure(stage, marker, rc, reply, record)
            assert mid and mid != baseline, reply
        finally:
            conn.execute(f"DROP TRIGGER {marker}")
            conn.commit()

    # The Python SDK reports both stages before invoking the handler; an uncommitted
    # stage does not prove the delivered handler was prevented from executing.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if any(row["id"] == "stage-fault" for row in executions(lab.root)):
            break
        time.sleep(0.02)
    # Complete a second call in the same generation before taking the final failure snapshot.
    require(lab.echo("still-healthy"), "completed")
    seen = [row for row in executions(lab.root) if row["id"] == "stage-fault"]
    assert len(seen) <= 1 and all(row["message_id"] == mid for row in seen), seen
    assert state(lab.db, mid) == record, "a later receipt changed the failed transition's ledger"

    termination = abort_owned_kernel(lab, "recover after verified durable stage UPDATE abort")
    lab.start()
    lab.attach("worker0", "restarted")
    require(lab.echo("after-restart"), "completed")
    final = state(lab.db, mid)
    assert not final["live"] and not final["outbox"], final
    assert [row[0] for row in final["audit"]] == ["execution_failed"], final
    data = json.loads(final["audit"][0][1])
    assert data.get("error") == "kernel_restarted_with_inflight_delivery", data
    assert data.get("execution_outcome") == "unknown", data
    assert [row for row in executions(lab.root) if row["id"] == "stage-fault"] == seen, "old request re-executed"
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
    assert ledger["live"] == ledger["outbox"] == 0, ledger
    return {"stage": stage, "fault": marker, "reply": reply, "before_restart": before,
            "observed_handler_entries_before_restart": len(seen), "after_restart": data, "ledger": ledger, "host_termination": termination}
