"""A02.04: verify a rejected domain identifier against a valid otherwise identical spec."""
import json
from pathlib import Path
import sys

from oracles.ledger import query, executions
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "attach_domain_identifier", "title": "Invalid declared domain identifier leaves the valid route intact",
    "families": ["A02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/startup_marker_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    _, old = lab.attach("worker0")
    old_pid = old["data"]["pid"]
    def handler(role):
        rc, reply = lab.ctl("handlers", "--target", role + ".echo", "--json")
        assert rc == 0, reply
        return reply["data"]["handlers"]
    def listed():
        rc, reply = lab.ctl("list")
        assert rc == 0, reply
        return {r["domain_id"]: r["pid"] for r in reply["data"]["domains"]}
    def outcome(receipt):
        rows = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (receipt["message_id"],))
        assert len(rows) == 1 and (rows[0][0], json.loads(rows[0][1])) == ("completed", receipt["data"]), rows

    old_instance = handler("worker0")[0]["instance_id"]
    marker = lab.root / "startup-entry.json"
    wrapper = Path(__file__).resolve().parents[2] / "domains/python/startup_marker_probe.py"
    spec = {"domain_id": "worker1", "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(wrapper), str(marker), "worker1", "valid", str(lab.root)],
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    invalid = "worker.invalid"
    path = lab.root / "invalid_domain.json"
    lab.save(path, {**spec, "domain_id": invalid})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    assert rc != 0 and reply.get("error") == "invalid_spec", reply
    assert "domain_id" in reply["message"] and invalid in reply["message"], reply
    assert not marker.exists() and invalid not in listed()
    assert not handler("worker1")
    assert listed().get("worker0") == old_pid and has_running_pid(old_pid)
    assert handler("worker0")[0]["instance_id"] == old_instance
    receipt = require(lab.echo("after_invalid_domain"), "completed")
    assert receipt["data"] == {"id": "after_invalid_domain", "role": "worker0", "generation": "old"}
    outcome(receipt)
    path = lab.root / "valid_entry.json"
    lab.save(path, spec)
    rc, reply = lab.ctl("attach", "--spec", str(path))
    assert rc == 0, reply
    lab.names.add("worker1")
    wait_for(lambda: len(handler("worker1")) == 1, "positive control registered")
    new_pid = reply["data"]["pid"]
    assert json.loads(marker.read_text(encoding="utf-8"))["pid"] == new_pid
    assert new_pid != old_pid and has_running_pid(new_pid)
    assert listed().get("worker1") == new_pid
    assert [x["id"] for x in executions(lab.root)] == ["after_invalid_domain"]
    return {"refusal": "invalid_spec", "field": "domain_id", "owner_pid_and_route_unchanged": True, "positive_control_registered": True,
            "startup_marker_pid_matches": True, "healthy_durable_calls": 1}
