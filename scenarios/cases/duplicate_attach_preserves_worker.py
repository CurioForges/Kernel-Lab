"""Distinguish a valid duplicate attach refusal from a broken candidate."""
import json
from pathlib import Path
import sys

from oracles.ledger import executions, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id": "duplicate_attach_preserves_worker", "title": "A valid duplicate attach leaves the original worker active",
    "families": ["A02", "A05", "J01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/startup_marker_probe.py",
                "oracles/ledger.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    role = "worker0"
    marker = lab.root / "candidate-started.json"
    candidate = lab.root / "duplicate-candidate.json"
    wrapper = Path(__file__).resolve().parents[2] / "domains/python/startup_marker_probe.py"
    spec = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(wrapper), str(marker), role, "candidate", str(lab.root)],
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    lab.save(candidate, spec)
    _, old = lab.attach(role, "original")
    original_pid = old["data"]["pid"]

    def listed():
        rc, result = lab.ctl("list")
        assert rc == 0, result
        return [(d["domain_id"], d["pid"]) for d in result["data"]["domains"]]

    def call(label, generation):
        receipt = require(lab.echo(label), "completed")
        assert receipt["data"] == {"id": label, "role": role, "generation": generation}, receipt
        rows = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (receipt["message_id"],))
        assert len(rows) == 1 and (rows[0][0], json.loads(rows[0][1])) == ("completed", receipt["data"]), rows
        return receipt["message_id"]

    def instance():
        rc, reply = lab.ctl("handlers", "--target", role + ".echo", "--json")
        assert rc == 0 and reply["data"]["count"] == 1, reply
        return reply["data"]["handlers"][0]["instance_id"]

    original_instance = instance()
    assert original_instance > 0 and has_running_pid(original_pid)
    first = call("before_duplicate", "original")
    code, reply = lab.ctl("attach", "--spec", str(candidate))
    assert code != 0 and reply.get("error") == "already_attached", reply
    assert listed() == [(role, original_pid)]
    assert instance() == original_instance and has_running_pid(original_pid)
    second = call("after_duplicate", "original")
    assert not marker.exists(), "duplicate candidate reached its entry point"

    # A separate no-spec operation reads the authoritative saved launch spec,
    # rather than inferring it from the still-running process.
    rc, reply = lab.ctl("update", role)
    assert rc == 0 and reply["ok"], reply
    assert instance() != original_instance and not marker.exists()
    [(name, reloaded_pid)] = listed()
    assert name == role and reloaded_pid != original_pid and has_running_pid(reloaded_pid)
    reloaded = call("after_no_spec_update", "original")

    rc, reply = lab.ctl("detach", role)
    assert rc == 0 and listed() == [], reply
    lab.names.remove(role)
    assert not marker.exists(), "duplicate entered before original detached"
    rc, reply = lab.ctl("attach", "--spec", str(candidate))
    assert rc == 0, reply
    lab.names.add(role)
    wait_for(lambda: lab.ctl("handlers", "--target", role + ".echo", "--json")[1]
             .get("data", {}).get("count") == 1, "same candidate now registered")
    assert json.loads(marker.read_text(encoding="utf-8"))["pid"] == reply["data"]["pid"]
    assert instance() != original_instance
    third = call("after_real_attach", "candidate")
    assert [x["message_id"] for x in executions(lab.root)] == [first, second, reloaded, third]
    return {"duplicate_status": "already_attached", "old_pid_unchanged": True,
            "old_instance_unchanged": True,
            "candidate_entered_on_duplicate": False, "same_candidate_registered_after_detach": True,
            "cached_spec_retained": True, "independent_terminal_rows": 4}
