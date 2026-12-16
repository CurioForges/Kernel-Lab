"""Neither an active nor a terminal progress event is a business receipt."""
import json
import subprocess
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.progress_state_isolation import attach, wait_for
from scenarios.common import require

CASE = {
    "id": "progress_business_outcome", "title": "Progress and durable business outcomes are independent",
    "families": ["H06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/progress_outcome_probe.py",
                "domains/python/progress_state_probe.py", "scenarios/cases/progress_state_isolation.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    attach(lab, "listener", "snapshot")
    wait_for((lab.root / "progress-subscribed").exists, "listener subscribed")
    spec = lab.root / "outcome-worker.json"
    worker = Path(__file__).resolve().parents[2] / "domains/python/progress_outcome_probe.py"
    lab.save(spec, {"domain_id": "worker", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(worker), str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.run", "--json")[1]
             .get("data", {}).get("count"), "outcome fixture ready")

    def matching_active(mode):
        data = require(lab.call("listener.snapshot", "Snapshot", {}), "completed")["data"]
        return [r for r in data["progress"] if r["source_domain"] == "worker" and r["key"] == mode]

    def get_log(message):
        try:
            rows = jsonl(lab.root / "progress-live.jsonl")
        except ValueError:
            return None
        matches = [r for r in rows if r["message"] == message]
        assert len(matches) <= 1
        return matches[0] if matches else None

    witnessed = []
    for mode, progress, status, payload in (
        ("completed_then_rejected", "completed", "execution_failed", {"fixture": "rejected"}),
        ("failed_then_completed", "failed", "completed", {"fixture": "success"}),
    ):
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("worker.run", "Run", {"mode": mode})],
                                  cwd=lab.root, env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True)
        try:
            name = "lab-progress-result-" + mode
            running = wait_for(lambda: get_log(name + "-running"), mode + " running broadcast")
            mid = (lab.root / (mode + "-id")).read_text(encoding="ascii")

            def audit():
                return query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))

            def started():
                return query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)) == [("started",)]

            assert running["state"] == "running" and running["waiting"] and running["frac"] == .125
            active = matching_active(mode)
            assert len(active) == 1 and active[0] == running
            assert started() and not audit() and caller.poll() is None

            (lab.root / (mode + "-terminal")).touch(exist_ok=False)
            terminal = wait_for(lambda: get_log(name + "-terminal"), mode + " terminal broadcast")
            assert (terminal["source_domain"], terminal["key"], terminal["state"],
                    terminal["frac"], terminal["done"], terminal["waiting"]) == (
                        "worker", mode, progress, .75, True, False)
            assert not matching_active(mode)
            assert started() and not audit() and caller.poll() is None

            (lab.root / (mode + "-business")).touch(exist_ok=False)
            stdout, _ = caller.communicate(timeout=15)
            reply = json.loads(stdout)
            assert (reply["message_id"], reply["status"], reply["data"]) == (mid, status, payload), reply
            assert (caller.returncode == 0) == (status == "completed")
            rows = audit()
            assert len(rows) == 1 and (rows[0][0], json.loads(rows[0][1])) == (status, payload), rows
            assert not matching_active(mode)
            witnessed.append({"progress": progress, "business": status, "still_started_after_progress": True})
        finally:
            if caller.poll() is None:
                caller.kill()
                caller.communicate(timeout=5)

    assert not query(lab.db, "SELECT message FROM hub_logs WHERE message LIKE 'lab-progress-result-%'")
    return {"witnessed": witnessed, "persisted_progress_rows": 0}
