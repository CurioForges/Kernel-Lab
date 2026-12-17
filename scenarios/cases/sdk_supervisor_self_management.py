"""Observe SDK self-stop/self-restart from a still-running independent domain."""
import json
from pathlib import Path
import sys

from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require

CASE = {
    "id": "sdk_supervisor_self_management", "title": "SDK self-stop and self-restart converge without a self-lock",
    "families": ["C11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/self_management_probe.py",
                "domains/python/observer_query_probe.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/source_disconnect.py", "scenarios/common.py"],
}


def run(lab):
    scripts = Path(__file__).resolve().parents[2] / "domains/python"
    def attach(role, script, args, route):
        spec = lab.root / f"{role}.json"
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(scripts / script), *args], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, result = lab.ctl("attach", "--spec", str(spec))
        if rc:
            raise RuntimeError(f"fixture attach failed: {result}")
        lab.names.add(role)
        eventually(lambda: route_count(lab, route) == 1, route + " ready")
        return result["data"]["pid"]

    lab.attach("worker0")
    require(lab.echo("self-control-before"), "completed")
    attach("sampler", "observer_query_probe.py", [], "sampler.query")
    samples = {}
    for role, command in (("selfstop", "StopDomain"), ("selfrestart", "RestartDomain")):
        route = role + ".go"
        old = attach(role, "self_management_probe.py", [role], route)
        initial = require(lab.call(route, "ManageSelf", {}), "completed")
        assert initial["data"]["pid"] == old and has_running_pid(old)
        rc, original = lab.cli(*lab.call_args(route, "ManageSelf", {"command": command}), timeout=18)
        assert rc != 0 and original["status"] == "execution_failed", original
        eventually(lambda: not has_running_pid(old), f"{command} old PID gone")

        def observed():
            require(lab.call("sampler.query", "Query", {"label": role, "params": {"source_domain": role}}), "completed")
            events = json.loads((lab.root / f"query-{role}.json").read_text(encoding="utf-8"))["events"]
            return [e for e in events if e["target"] == "kernel.supervisor"
                    and e["message_type"] == command and e["status"] == "completed"]
        terminal = eventually(observed, f"{command} observed completion")
        assert len(terminal) == 1 and terminal[0]["source_domain"] == role
        outcome = terminal[0]["details"]
        assert outcome["domain_id"] == role
        if command == "StopDomain":
            assert outcome == {"domain_id": role, "status": "stopped", "was_running": True}
            eventually(lambda: route_count(lab, route) == 0, "stopped route absent")
            require(lab.call(route, "ManageSelf", {}), "target_invalid")
            new = None
        else:
            assert outcome["status"] == "restarted" and outcome["pid"] != old
            new = outcome["pid"]
            eventually(lambda: route_count(lab, route) == 1, "replacement route ready")
            healthy = require(lab.call(route, "ManageSelf", {}), "completed")
            assert healthy["data"]["pid"] == new and has_running_pid(new)
        require(lab.echo("unrelated-after-" + role), "completed")
        samples[command] = {"old_pid": old, "new_pid": new, "observed_terminal": terminal[0],
                            "original_caller_status": original["status"]}
    assert lab.p.poll() is None
    return samples
