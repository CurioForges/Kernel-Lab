"""Compare explicit lifecycle operations with an ordinary fixture's natural exit."""
import json
import subprocess
import sys
from pathlib import Path

from oracles.ledger import jsonl, snapshot
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.cases.target_exit_effects import attach
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "supervisor_inflight_terminal",
    "title": "Explicit stop and restart resolve owned Started deliveries once",
    "families": ["C10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/exit_effect_probe.py",
                "domains/python/lifecycle_action_probe.py", "oracles/ledger.py", "oracles/target_exit.py", "scenarios/cases/source_disconnect.py",
                "scenarios/cases/target_exit_effects.py", "scenarios/common.py", "scenarios/recovery_fixture.py"],
}


def action(lab, operation, role):
    out = require(lab.call("manager.action", "Action", {"domain": role, "op": operation}), "completed")["data"]
    assert out["status"] == "completed", out
    return out["result"]


def exercise(lab, operation):
    natural = operation == "natural"
    role = "naturalcaller" if natural else "worker0"
    if natural:
        attach(lab, role, "before_effect", "original")
        target, kind, data = role + ".apply", "Apply", {}
    else:
        lab.attach(role)
        target, kind, data = role + ".echo", "Echo", {"id": operation, "mode": "sleep"}

    def entries():
        if natural:
            return [r["message_id"] for r in jsonl(lab.root / (role + "-entered.jsonl"))]
        return [r["message_id"] for r in jsonl(lab.root / (role + "-executions.jsonl"))
                if r["id"] in {operation, "fresh-" + operation}]

    def routes():
        rc, out = lab.ctl("handlers", "--target", target, "--view", "directory", "--json")
        assert rc == 0, out
        return out["data"]["handlers"]

    old, = routes()
    caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args(target, kind, data)], cwd=lab.root,
                              env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        mid, = eventually(entries, operation + " independent handler entry")
        def started():
            live = state(lab.db, mid)
            return ([row[0] for row in live["live"]] == ["started"] and len(live["outbox"]) == 1
                    and not live["audit"] and caller.poll() is None)
        eventually(started, operation + " durable Started")
        if natural:
            (lab.root / (role + "-exit-gate")).touch(exist_ok=False)
        else:
            admin = action(lab, operation, role)
            assert (admin["was_running"] is True if operation == "stop" else admin["status"] == "restarted"), admin
        raw, _ = caller.communicate(timeout=15)
        rep = require((caller.returncode, json.loads(raw)), "execution_failed")
    finally:
        if caller.poll() is None:
            caller.kill()
            caller.communicate(timeout=5)
    assert rep["message_id"] == mid
    assert rep["data"]["execution_outcome"] == "unknown" and rep["data"]["domain"] == role, rep
    assert rep["data"]["error"] == "target_domain_faulted", rep

    def terminal():
        result = state(lab.db, mid)
        assert not result["live"] and not result["outbox"], result
        assert [(status, json.loads(value)) for status, value in result["audit"]] == [
            ("execution_failed", rep["data"])]
        return result["audit"]

    once = terminal()
    assert entries() == [mid]
    if operation != "restart":
        eventually(lambda: route_count(lab, target) == 0, "old route removed")
        require(lab.call(target, kind, data), "target_invalid")
        if natural:
            assert not (lab.root / (role + "-effect.log")).exists()
            rc, out = lab.ctl("detach", role)
            assert rc == 0, out
            lab.names.remove(role)
            attach(lab, role, "before_effect", "fresh")
        else:
            assert action(lab, "start", role)["status"] == "started"
    eventually(lambda: route_count(lab, target) == 1, "fresh route active")
    new, = routes()
    assert new["instance_id"] != old["instance_id"], (old, new)
    fresh = require(lab.call(target, kind, {} if natural else {"id": "fresh-" + operation, "mode": "echo"}),
                    "completed")
    assert entries() == [mid, fresh["message_id"]]
    assert terminal() == once
    assert [r[0] for r in state(lab.db, fresh["message_id"])["audit"]] == ["completed"]
    rc, out = lab.ctl("detach", role)
    assert rc == 0, out
    lab.names.remove(role)
    return {"interrupted_id": mid, "fresh_id": fresh["message_id"], "reason": rep["data"]["reason"],
            "old_instance": old["instance_id"], "new_instance": new["instance_id"]}


def run(lab):
    path = lab.root / "manager.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/lifecycle_action_probe.py"
    lab.save(path, {"domain_id": "manager", "command": sys.executable, "args": [str(fixture)],
                    "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    assert rc == 0, reply
    lab.names.add("manager")
    eventually(lambda: route_count(lab, "manager.action") == 1, "lifecycle manager registered")
    result = {op: exercise(lab, op) for op in ("natural", "stop", "restart")}
    assert result["stop"]["reason"] == "domain stopped by kernel supervisor", result
    assert result["restart"]["reason"] == "domain restarted", result
    assert result["natural"]["reason"] not in (result["stop"]["reason"], result["restart"]["reason"]), result
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"]
    assert ledger["live"] == ledger["outbox"] == 0, ledger
    return result
