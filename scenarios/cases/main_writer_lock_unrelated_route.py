"""Exercise a public nonpersistent SDK route while a distinct writer holds SQLite."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time

from oracles.ledger import jsonl
from scenarios.cases.delivery_policy_trajectories import attach, wait_for
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.recovery_fixture import state

CASE = {
    "id": "main_writer_lock_unrelated_route",
    "title": "An unrelated Volatile SDK route completes before worker-independent writer unlock",
    "families": ["E08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/lock_volatile_source.py",
                "domains/python/delivery_policy_probe.py", "oracles/ledger.py",
                "scenarios/cases/delivery_policy_trajectories.py",
                "scenarios/cases/main_writer_lock_control.py", "scenarios/recovery_fixture.py"],
}


def run(lab):
    attach(lab, "target", "work")
    spec = lab.root / "locksource.json"
    lab.save(spec, {"domain_id": "locksource", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/lock_volatile_source.py")],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"source attach failed: {reply}")
    lab.names.add("locksource")
    wait_for(lambda: lab.ctl("handlers", "--target", "locksource.ready", "--json")[1]
             .get("data", {}).get("count") == 1, "Volatile driver registered")

    def execute(label):
        (lab.root / ("release-" + label)).touch(exist_ok=False)
        result_file = lab.root / ("volatile-result-" + label)
        started = time.monotonic_ns()
        (lab.root / ("emit-" + label)).touch(exist_ok=False)
        wait_for(result_file.is_file, f"Volatile request {label} terminated", 8)
        ended = time.monotonic_ns()
        got = json.loads(result_file.read_text(encoding="utf-8"))
        mid, result = got["sent"], got["result"]
        assert result["message_id"] == mid and result["status"] == "completed", result
        assert result["data"] == {"marker": label}
        for name in ("entries", "effects"):
            trace = jsonl(lab.root / (name + ".jsonl"))
            assert [r for r in trace if r["case"] == label] == [
                {"case": label, "id": mid, "kind": "Volatile"}]
        assert not any(state(lab.db, mid).values()), "Volatile call unexpectedly persisted"
        return {"message_id": mid, "start_ns": started, "end_ns": ended}

    before = execute("baseline")
    with closing(sqlite3.connect(lab.db, timeout=5, isolation_level=None)) as holder:
        holder.execute("BEGIN IMMEDIATE")
        acquired = time.monotonic_ns()
        try:
            busy_before = competing_writer(lab.db, True)
            during = execute("during")
            busy_after = competing_writer(lab.db, True)
            assert holder.in_transaction
        finally:
            holder.execute("ROLLBACK")
            released = time.monotonic_ns()
    after = execute("after")
    assert acquired < during["start_ns"] < during["end_ns"] < released
    assert before["end_ns"] < acquired < released < after["start_ns"]
    mids = {r["message_id"] for r in (before, during, after)}
    assert len(mids) == 3
    for name in ("entries", "effects"):
        assert [(r["case"], r["id"]) for r in jsonl(lab.root / (name + ".jsonl"))] == [
            (label, r["message_id"]) for label, r in zip(("baseline", "during", "after"), (before, during, after))]
    return {"policy": "Volatile", "writer_interval_ns": [acquired, released],
            "competing_sqlite_writer_before_after": [busy_before, busy_after],
            "calls": {"baseline": before, "lock_held": during, "after_release": after}}
