"""Compare public observation and the authoritative ledger after a real BUSY admission."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from oracles.ledger import executions, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.common import require

CASE = {
    "id": "busy_admission_observer", "title": "Observer and durable ledger agree on failed admission",
    "families": ["D10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_query_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/main_writer_lock_control.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    lab.attach("worker0")
    spec = lab.root / "sampler.json"
    probe = Path(__file__).resolve().parents[2] / "domains/python/observer_query_probe.py"
    lab.save(spec, {"domain_id": "sampler", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(probe)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"observer fixture attach failed: {reply}")
    lab.names.add("sampler")
    wait_for(lambda: lab.ctl("handlers", "--target", "sampler.query", "--json")[1]
             .get("data", {}).get("count") == 1, "observer route registered")

    def observe(label, mid):
        require(lab.call("sampler.query", "Query", {"label": label, "params": {"message_id": mid}}), "completed")
        result = json.loads((lab.root / f"query-{label}.json").read_text(encoding="utf-8"))
        events = result["events"]
        assert result["count"] == len(events)
        assert all(e["message_id"] == mid for e in events)
        return events

    def ledger(mid):
        return [query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,)),
                query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)),
                query(lab.db, "SELECT delivery_id FROM kernel_outbox WHERE delivery_id=?", (mid,))]

    before = require(lab.echo("observer-busy-before"), "completed")["message_id"]
    assert [e["status"] for e in observe("control", before)] == ["sent", "received", "started", "completed"]
    assert ledger(before) == [[("completed",)], [], []]
    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            assert competing_writer(lab.db, True) == "SQLITE_BUSY"
            rc, failed = lab.cli(*lab.call_args("worker0.echo", "Echo",
                                 {"id": "observer-busy-failed", "mode": "echo"}), timeout=25)
            assert competing_writer(lab.db, True) == "SQLITE_BUSY"
            assert rc != 0 and failed["status"] == "execution_failed"
            mid = failed["message_id"]
            data = failed["data"]
            assert data["error"] == "kernel_persistence_failed" and data["persisted"] is False
            assert "database is locked" in data["reason"].lower()
            inside = ledger(mid)
            assert inside == [[], [], []]
        finally:
            lock.execute("ROLLBACK")
    events = observe("failure", mid)
    assert len(events) == 1 and events[0]["status"] == "execution_failed", events
    assert events[0]["details"] == data, events
    assert events[0]["logical_id"] == failed["logical_id"]
    outside = ledger(mid)
    assert outside == inside
    after = require(lab.echo("observer-busy-after"), "completed")["message_id"]
    assert [e["status"] for e in observe("recovery", after)] == ["sent", "received", "started", "completed"]
    assert ledger(after) == [[("completed",)], [], []] and ledger(mid) == inside
    assert [r["message_id"] for r in executions(lab.root)] == [before, after]
    return {"failure": failed, "observer": events[0], "observation_count": len(events),
            "ledger_during_lock": inside, "ledger_after_unlock": outside, "completed_controls": [before, after]}
