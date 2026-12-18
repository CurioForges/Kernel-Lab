"""Verify fault/restart snapshots and a separate observer stream after host replacement."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl
from scenarios.common import require
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id": "observer_restart_streams", "title": "Observer follows auto-restart and starts a new stream on host replacement",
    "families": ["H10", "H11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/observer_lifecycle_probe.py",
                "domains/python/observer_restart_probe.py", "oracles/ledger.py", "scenarios/common.py",
                "domains/python/observer_query_probe.py", "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    def attach(role, script, route, **options):
        config = lab.root / f"{role}-restart.json"
        path = Path(__file__).resolve().parents[2] / "domains/python" / script
        lab.save(config, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                          "args": [str(path)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False, **options})
        rc, reply = lab.ctl("attach", "--spec", str(config))
        if rc:
            raise RuntimeError(f"fixture attach failed: {reply}")
        lab.names.add(role)
        end = time.monotonic() + 10
        while not lab.ctl("handlers", "--target", f"{role}.{route}", "--json")[1].get("data", {}).get("count"):
            if time.monotonic() >= end:
                raise RuntimeError(f"fixture could not activate {role}")
            time.sleep(.04)

    def history():
        try:
            return jsonl(lab.root / "lifecycle-snapshots.jsonl")
        except ValueError:
            return []

    def find(predicate, label):
        end = time.monotonic() + 12
        while time.monotonic() < end:
            for row in history():
                domains = {r["domain_id"]: r for r in row["domains"]}
                if predicate(row, domains):
                    return row, domains
            time.sleep(.04)
        raise RuntimeError("restart observer checkpoint missing: " + label)

    def runtime(label, state, status, pid):
        require(lab.call("sampler.query", "Query", {
            "runtime": True, "label": label, "params": {"domain_id": "flaky"}}), "completed")
        result = json.loads((lab.root / f"query-{label}.json").read_bytes())
        row, = result["domains"]
        assert result["count"] == 1 and row["domain_id"] == "flaky"
        assert row["instance_id"] == state["generation"] and row["status"].lower() == status, (label, row, state)
        assert row["process"]["pid"] == pid, (label, row)
        assert ("flaky.health" in row["routes"]) == (status == "active"), (label, row)
        return {"generation": row["instance_id"], "status": status, "pid": pid}

    attach("witness", "observer_lifecycle_probe.py", "ready")
    attach("sampler", "observer_query_probe.py", "query")
    attach("flaky", "observer_restart_probe.py", "health",
           auto_restart=True, max_restarts=1, restart_delay_ms=4500)
    before, active = find(lambda _, d: d.get("flaky", {}).get("status") == "active", "initial Active")
    original = active["flaky"]["generation"]
    first_pid = require(lab.call("flaky.health", "Health", {}), "completed")["data"]
    assert not first_pid["after_exit"] and has_running_pid(first_pid["pid"])
    checked_active = runtime("auto_initial", active["flaky"], "active", first_pid["pid"])
    (lab.root / "flaky-arm-exit").touch(exist_ok=False)

    fault, failed = find(lambda r, d: r["revision"] > before["revision"]
                         and d.get("flaky", {}).get("status") == "faulted", "Faulted before auto-restart")
    assert failed["flaky"]["generation"] == original
    deadline = time.monotonic() + 2.0
    while has_running_pid(first_pid["pid"]):
        if time.monotonic() >= deadline:
            raise RuntimeError("native exit not observed within the fault window")
        time.sleep(.02)
    checked_fault = runtime("auto_fault", failed["flaky"], "faulted", None)
    require(lab.call("flaky.health", "Health", {}), "target_invalid")
    recovered, running = find(lambda r, d: r["revision"] > fault["revision"]
                              and d.get("flaky", {}).get("status") == "active"
                              and d["flaky"]["generation"] > original, "new generation Active")
    witness = require(lab.call("flaky.health", "Health", {}), "completed")["data"]
    assert witness["after_exit"] and witness["pid"] != first_pid["pid"]
    assert has_running_pid(witness["pid"]) and not has_running_pid(first_pid["pid"])
    checked_restarted = runtime("auto_restarted", running["flaky"], "active", witness["pid"])
    assert int((lab.root / "flaky-exited").read_text()) == first_pid["pid"]
    assert fault["stream_id"] == recovered["stream_id"] == before["stream_id"]
    first_stream = before["stream_id"]
    previous_revisions = [r["revision"] for r in history() if r["stream_id"] == first_stream]
    assert previous_revisions == sorted(previous_revisions)

    # Only the case's own managed processes are detached; start a new isolated
    # kernel against the identical database, not against a production socket.
    lab.close()
    lab.start()
    attach("witness", "observer_lifecycle_probe.py", "ready")
    new_stream, reattached = find(lambda r, d: r["stream_id"] != first_stream and "witness" in d,
                                  "fresh stream baseline")
    assert "flaky" not in reattached
    require(lab.call("flaky.health", "Health", {}), "target_invalid")
    attach("flaky", "observer_restart_probe.py", "health")
    latest, second = find(lambda r, d: r["stream_id"] == new_stream["stream_id"]
                          and d.get("flaky", {}).get("status") == "active", "new stream reflects real attach")
    assert latest["revision"] > new_stream["revision"] and second["flaky"]["generation"] > 0
    consumer = history()
    first_new = next(i for i, row in enumerate(consumer) if row["stream_id"] == new_stream["stream_id"])
    assert all(r["stream_id"] == new_stream["stream_id"] for r in consumer[first_new:]), "old stream reappeared"
    assert all(r["stream_id"] == first_stream for r in consumer[:first_new])
    return {"faulted_generation": original, "auto_restarted_generation": running["flaky"]["generation"],
            "distinct_native_process_witness": True, "same_stream_during_auto_restart": True,
            "fresh_stream_after_host_replacement": True, "did_not_pressure_the_observer_queue": True,
            "runtime_checkpoints": [checked_active, checked_fault, checked_restarted],
            "checkpoint_revisions": [before["revision"], fault["revision"], recovered["revision"]], "first_stream": first_stream}
