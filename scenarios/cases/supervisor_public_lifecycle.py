"""Use a real supervised domain to distinguish stop, restart, detach and unknown targets."""
import sys
import time
from pathlib import Path

from oracles.ledger import executions
from scenarios.common import require

CASE = {
    "id": "supervisor_public_lifecycle", "title": "Public supervisor operations preserve live and detached states",
    "families": ["J01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/lifecycle_action_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    path = lab.root / "manager.json"
    lab.save(path, {"domain_id": "manager", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/lifecycle_action_probe.py")],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"manager fixture attach failed {reply}")
    lab.names.add("manager")

    def route(name):
        rc, reply = lab.ctl("handlers", "--target", name, "--json")
        if rc:
            raise RuntimeError(f"route query failed for {name}")
        return reply["data"]["handlers"]

    def ready(name):
        end = time.monotonic() + 12
        while time.monotonic() < end:
            found = route(name)
            if found:
                return found[0]
            time.sleep(.05)
        raise RuntimeError(f"required route did not appear: {name}")

    def action(op, name, status="completed", error=None):
        value = require(lab.call("manager.action", "Action", {"domain": name, "op": op}), "completed")["data"]
        assert value["status"] == status, value
        if error is not None:
            assert value["result"]["error"] == error, value
        return value["result"]

    def domains():
        rc, reply = lab.ctl("list")
        assert rc == 0
        return {r["domain_id"]: r for r in reply["data"]["domains"]}

    ready("manager.action")
    assert action("stop", "notdefined")["was_running"] is False
    for op, error in (("start", "spawn_failed"), ("restart", "restart_failed"), ("update", "update_failed")):
        action(op, "notdefined", "execution_failed", error)
    assert "notdefined" not in domains()

    lab.attach("worker0")
    before = ready("worker0.echo")["instance_id"]
    assert require(lab.echo("attached"), "completed")["data"]["generation"] == "old"
    assert action("stop", "worker0")["was_running"] is True
    assert domains()["worker0"]["status"] == "stopped" and domains()["worker0"]["pid"] is None
    assert action("stop", "worker0")["was_running"] is False
    assert not route("worker0.echo")
    require(lab.echo("stopped"), "target_invalid")

    assert action("start", "worker0")["status"] == "started"
    started = ready("worker0.echo")["instance_id"]
    assert started > before
    assert require(lab.echo("started"), "completed")["data"]["generation"] == "old"

    assert action("restart", "worker0")["status"] == "restarted"
    restarted = ready("worker0.echo")["instance_id"]
    assert restarted > started
    assert require(lab.echo("restarted"), "completed")["data"]["generation"] == "old"

    assert action("update", "worker0")["instance_id"] > restarted
    assert require(lab.echo("updated"), "completed")["data"]["generation"] == "old"
    assert lab.ctl("detach", "worker0")[0] == 0
    lab.names.remove("worker0")
    assert "worker0" not in domains() and not route("worker0.echo")
    require(lab.echo("detached"), "target_invalid")
    action("start", "worker0", "execution_failed", "spawn_failed")
    assert "worker0" not in domains()
    assert [r["id"] for r in executions(lab.root)] == ["attached", "started", "restarted", "updated"]
    return {"native_lifecycle_steps": ["attach", "stop", "duplicate_stop", "start", "restart", "update", "detach"],
            "unknown_not_created": True, "stopped_spec_is_retained": True, "detached_spec_is_removed": True}
