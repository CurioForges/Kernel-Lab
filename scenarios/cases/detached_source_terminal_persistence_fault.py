"""Observe a terminal write failure after the originating SDK domain detached."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "detached_source_terminal_persistence_fault",
    "title": "A detached source cannot receive an unpersisted terminal result",
    "families": ["D13"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py", "domains/python/probe.py",
                "domains/python/observer_query_probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py", "scenarios/cases/source_disconnect.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py", "scenarios/terminal_delete_fixture.py"],
}
MARKER = "lab_detached_source_terminal_audit_abort"


def run(lab):
    probe = Path(__file__).resolve().parents[2] / "domains/python/observer_query_probe.py"
    spec = lab.root / "sampler.json"
    lab.save(spec, {"domain_id": "sampler", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(probe)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"observer did not attach: {reply}")
    lab.names.add("sampler")
    eventually(lambda: route_count(lab, "sampler.query") == 1, "observer route")
    attach(lab, "source", "begin", "original")
    attach(lab, "target", "finish", "original")
    rc, status = lab.ctl("list")
    assert rc == 0
    pid = {row["domain_id"]: row["pid"] for row in status["data"]["domains"]}
    assert all(has_running_pid(pid[role]) for role in ("source", "target"))
    entered = lab.root / "target-original-entered.jsonl"
    effect = lab.root / "target-original-effect.jsonl"
    times = {}
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    with (lab.root / "source-call.log").open("wb") as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.begin", "Begin", {})],
                                  cwd=lab.root, env=lab.env, stdout=out, stderr=out, **flags)
        try:
            mid = eventually(lambda: next((r["message_id"] for r in jsonl(entered)), None), "target entered")
            eventually(lambda: [r[0] for r in state(lab.db, mid)["live"]] == ["started"], "real Started")
            pre = state(lab.db, mid)
            assert len(pre["outbox"]) == 1 and not pre["audit"] and not effect.exists()
            times["target_started"] = time.monotonic_ns()
            assert lab.ctl("detach", "source")[0] == 0
            lab.names.remove("source")
            eventually(lambda: not has_running_pid(pid["source"]), "original source process gone")
            assert route_count(lab, "source.begin") == 0 and caller.wait(timeout=8) != 0
            assert state(lab.db, mid) == pre and not effect.exists()
            times["source_absent"] = time.monotonic_ns()

            with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
                conn.execute("CREATE TABLE lab_terminal_fault_target(id TEXT NOT NULL)")
                conn.execute("INSERT INTO lab_terminal_fault_target VALUES(?)", (mid,))
                conn.execute(f"""CREATE TRIGGER {MARKER} BEFORE INSERT ON audit
                    WHEN NEW.message_id=(SELECT id FROM lab_terminal_fault_target)
                    BEGIN SELECT RAISE(ABORT, '{MARKER}'); END""")
                conn.commit()
                times["sql_fault_armed"] = time.monotonic_ns()
                try:
                    assert has_running_pid(pid["target"]) and not has_running_pid(pid["source"])
                    (lab.root / "release-worker").touch(exist_ok=False)
                    times["target_released"] = time.monotonic_ns()
                    eventually(effect.is_file, "independent target effect")
                    sample = 0

                    def feedback():
                        nonlocal sample
                        label = f"detached_fault_{sample}"
                        sample += 1
                        require(lab.call("sampler.query", "Query", {"label": label, "params": {"message_id": mid}}),
                                "completed")
                        events = json.loads((lab.root / f"query-{label}.json").read_bytes())["events"]
                        return events if any(e["status"] == "execution_failed" for e in events) else None

                    events = eventually(feedback, "observer saw actual failed audit INSERT")
                    terminal = [e for e in events if e["status"] in ("completed", "execution_failed")]
                    assert len(terminal) == 1 and terminal[0]["status"] == "execution_failed", events
                    failure = terminal[0]["details"]
                    assert terminal[0]["message_id"] == mid and failure["error"] == "kernel_persistence_failed"
                    assert MARKER in failure["reason"] and failure["persisted"] is False
                    assert failure["previous_status"] == "completed" and failure["execution_outcome"] == "unknown"
                    assert has_running_pid(pid["target"]) and not has_running_pid(pid["source"])
                    assert state(lab.db, mid) == pre and jsonl(entered) == jsonl(effect) == [{"message_id": mid}]
                    times["unpersisted_failure_observed"] = time.monotonic_ns()
                finally:
                    conn.execute(f"DROP TRIGGER {MARKER}")
                    conn.execute("DROP TABLE lab_terminal_fault_target")
                    conn.commit()
            times["sql_fault_removed"] = time.monotonic_ns()
        finally:
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)

    abort_owned_kernel(lab, "owned instance restart after detached source and witnessed rollback")
    lab.start()
    times["restarted"] = time.monotonic_ns()
    durable = state(lab.db, mid)
    assert not durable["live"] and not durable["outbox"] and len(durable["audit"]) == 1
    state_name, raw = durable["audit"][0]
    recovered = json.loads(raw)
    assert state_name == "execution_failed" and recovered["execution_outcome"] == "unknown"
    assert recovered["error"] == "kernel_restarted_with_inflight_delivery"
    assert MARKER not in raw
    attach(lab, "target", "finish", "fresh")
    new = require(lab.call("target.finish", "Finish", {}), "completed")["message_id"]
    assert new != mid and state(lab.db, mid) == durable
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (new,)) == [("completed",)]
    assert jsonl(entered) == jsonl(effect) == [{"message_id": mid}]
    assert jsonl(lab.root / "target-fresh-effect.jsonl") == [{"message_id": new}]
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0
    evidence = {"original_id": mid, "fresh_id": new, "timeline": times, "live_feedback": failure,
                "recovered_audit": recovered, "source_terminal_delivered": False}
    lab.save(lab.root / "detached-source-fault.json", evidence)
    return evidence
