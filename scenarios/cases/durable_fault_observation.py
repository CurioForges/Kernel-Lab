"""Correlate independently subscribed live observations with durable stage failures."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from oracles.ledger import executions, jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {"id": "durable_fault_observation",
        "title": "Live observer and durable ledger agree on progress and terminal rollback",
        "families": ["D10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/steady_observer_probe.py",
                    "oracles/ledger.py", "scenarios/common.py", "scenarios/recovery_fixture.py",
                    "scenarios/cases/delivery_policy_trajectories.py"]}

def run(lab):
    lab.attach("worker0")
    script = Path(__file__).resolve().parents[2] / "domains/python/steady_observer_probe.py"
    spec = lab.root / "steadyobserver.json"
    lab.save(spec, {"domain_id": "steadyobserver", "command": sys.executable,
                    "working_dir": str(lab.root), "args": [str(script)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("steadyobserver")
    wait_for((lab.root / "steady-subscribed").is_file, "ordinary observer subscribed")
    trace = lab.root / "steady-observations.jsonl"

    def events(mid):
        return [r["event"] for r in jsonl(trace) if r["event"]["message_id"] == mid]

    def terminal(mid):
        rows = events(mid)
        return rows if any(e["status"] in ("completed", "execution_failed") for e in rows) else None

    def control(label):
        result = require(lab.echo(label), "completed")
        rows = wait_for(lambda: terminal(result["message_id"]), label + " independent observer")
        assert [e["status"] for e in rows] == ["sent", "received", "started", "completed"]
        assert rows[-1]["details"] == result["data"]
        assert all(e["stats"]["dropped_total"] == 0 for e in rows)
        return result["message_id"]

    before = control("observer-fault-before")
    cases = (
        ("progress", "started", "received",
         "BEFORE UPDATE OF status ON messages WHEN OLD.target='worker0.echo' AND OLD.status='received' AND NEW.status='started'",
         ["sent", "received", "execution_failed"]),
        ("terminal", "completed", "started",
         "BEFORE DELETE ON messages WHEN OLD.target='worker0.echo' AND OLD.status='started'",
         ["sent", "received", "started", "execution_failed"]),
    )
    checked = []
    for label, proposed, previous, clause, stages in cases:
        marker = "lab_observer_" + label + "_abort"
        with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
            conn.execute(f"CREATE TRIGGER {marker} {clause} BEGIN SELECT RAISE(ABORT, '{marker}'); END")
            conn.commit()
            try:
                rc, result = lab.echo("observer-fault-" + label)
                mid = result["message_id"]
                data = result["data"]
                assert rc != 0 and result["status"] == "execution_failed", result
                assert data["error"] == "kernel_persistence_failed" and data["persisted"] is False
                assert data["previous_status"] == proposed and marker in data["reason"]
                assert data["execution_outcome"] == "unknown"
                observed = wait_for(lambda: terminal(mid), label + " independently observed failure")
                record = state(lab.db, mid)
                lab.save(lab.root / (label + "-observation-cut.json"),
                         {"reply": result, "events": observed, "ledger": record})
                assert [e["status"] for e in observed] == stages, observed
                assert observed[-1]["details"] == data, observed[-1]
                assert all(e["logical_id"] == result["logical_id"] and
                           e["target"] == "worker0.echo" and e["stats"]["dropped_total"] == 0
                           for e in observed)
                assert [r[0] for r in record["live"]] == [previous], record
                assert not record["audit"] and len(record["outbox"]) == 1
            finally:
                conn.execute(f"DROP TRIGGER {marker}")
                conn.commit()
        control("observer-fault-tail-" + label)
        assert events(mid) == observed and state(lab.db, mid) == record
        executed = [r for r in executions(lab.root) if r["id"] == "observer-fault-" + label]
        assert len(executed) == 1 and executed[0]["message_id"] == mid, executed
        checked.append({"phase": label, "id": mid, "stages": stages,
                        "persisted_status": previous, "actual_entries": executed})

    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (before,)) == [("completed",)]
    assert query(lab.db, "PRAGMA integrity_check") == [("ok",)]
    assert snapshot(lab.db)["duplicate_terminal"] == []
    lab.save(lab.root / "final-observation-witness.json", checked)
    return {"faults": checked, "live_observer": True, "uncommitted_stages_absent": True,
            "recovery_after_restart_tested": False}
