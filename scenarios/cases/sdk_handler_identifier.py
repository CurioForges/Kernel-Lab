"""A02.04: invalid public SDK handler declaration versus its corrected name."""
import json
from pathlib import Path
import sys
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from oracles.ledger import query

CASE = {
    "id": "sdk_handler_identifier", "title": "Public Python SDK rejects a dotted handler declaration",
    "families": ["A02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/handler_identifier_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}

def run(lab):
    _, attached = lab.attach("worker0")
    worker_pid = attached["data"]["pid"]
    script = Path(__file__).resolve().parents[2] / "domains/python/handler_identifier_probe.py"
    error_file = lab.root / "sdk-registration-error.json"
    spec = {"domain_id": "nameprobe", "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(script), "check.dotted", str(error_file)],
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    path = lab.root / "handler-name.json"

    def handlers(target):
        rc, reply = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]["handlers"]

    def deployed():
        rc, reply = lab.ctl("snapshot")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]

    def worker_call(id):
        receipt = require(lab.echo(id), "completed")
        assert receipt["data"] == {"id": id, "role": "worker0", "generation": "old"}
        rows = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (receipt["message_id"],))
        assert len(rows) == 1 and (rows[0][0], json.loads(rows[0][1])) == ("completed", receipt["data"]), rows

    old, = handlers("worker0.echo")
    worker_call("before")
    lab.save(path, spec)
    rc, started = lab.ctl("attach", "--spec", str(path))
    assert rc == 0 and started["ok"], started
    lab.names.add("nameprobe")
    rejected_pid = started["data"]["pid"]
    wait_for(lambda: error_file.exists() and not has_running_pid(rejected_pid), "SDK registration rejection")
    rejection = json.loads(error_file.read_text(encoding="utf-8"))
    assert rejection["pid"] == rejected_pid
    assert rejection["data"]["error"] == "invalid_handler_name" and rejection["status"] == "contract_invalid", rejection
    assert rejection["data"]["field"] == "handlers/0/name", rejection
    bad = deployed()
    assert all(not route.startswith("nameprobe.") for route in bad["routes"]), bad
    directory_rc, directory = lab.ctl("handlers", "--json")
    assert directory_rc == 0 and directory["ok"], directory
    assert "nameprobe." not in json.dumps(directory["data"]), directory
    assert has_running_pid(worker_pid)
    assert handlers("worker0.echo") == [old]
    worker_call("after")

    rc, detached = lab.ctl("detach", "nameprobe")
    assert rc == 0 and detached["ok"], detached
    lab.names.discard("nameprobe")
    spec["args"][1] = "check"
    lab.save(path, spec)
    rc, accepted = lab.ctl("attach", "--spec", str(path))
    assert rc == 0 and accepted["ok"], accepted
    lab.names.add("nameprobe")
    wait_for(lambda: len(handlers("nameprobe.check")) == 1, "corrected handler published")
    assert require(lab.call("nameprobe.check", "Check", {}), "completed")["data"] == {}
    return {"invalid": "check.dotted", "location": "handlers/0/name", "valid": "nameprobe.check",
            "original_pid_and_generation_unchanged": True, "durable_controls": 2}
