"""Verify one-way peer control from a surviving SDK issuer, observer and OS."""
import json
from pathlib import Path
import sys

from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require

CASE = {
    "id": "sdk_supervisor_one_way_peer", "title": "One-way SDK restart and stop of a separate peer",
    "families": ["C11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/one_way_peer_probe.py",
                "domains/python/observer_query_probe.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/source_disconnect.py", "scenarios/common.py"],
}


def run(lab):
    scripts = Path(__file__).resolve().parents[2] / "domains/python"

    def attach(role, script, args, route):
        path = lab.root / f"{role}.json"
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(scripts / script), *args], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, result = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"fixture attach failed: {result}")
        lab.names.add(role)
        eventually(lambda: route_count(lab, route) == 1, route + " ready")
        return result["data"]["pid"]

    attach("sampler", "observer_query_probe.py", [], "sampler.query")
    controller = attach("labcontroller", "one_way_peer_probe.py", [], "labcontroller.manage")
    old = attach("worker0", "probe.py", ["worker0", "old", str(lab.root)], "worker0.echo")
    lab.attach("worker1")
    require(lab.echo("peer-before"), "completed")
    receipts = {}

    def operation(kind, label):
        answer = require(lab.call("labcontroller.manage", "ManagePeer", {"operation": kind}), "completed")["data"]
        assert answer["status"] == "completed"
        require(lab.call("sampler.query", "Query", {"label": label, "params": {"message_id": answer["id"]}}), "completed")
        all_events = json.loads((lab.root / f"query-{label}.json").read_text(encoding="utf-8"))["events"]
        events = [e for e in all_events if e["status"] == "completed"]
        assert len(events) == 1
        e = events[0]
        assert (e["message_id"], e["source_domain"], e["target"], e["message_type"], e["details"]) == (
            answer["id"], "labcontroller", "kernel.supervisor", kind, answer["details"])
        assert answer["details"]["domain_id"] == "worker0"
        receipts[kind] = answer
        return answer["details"]

    restarted = operation("RestartDomain", "peer_restart")
    new = restarted["pid"]
    assert restarted["status"] == "restarted" and new != old
    eventually(lambda: not has_running_pid(old) and has_running_pid(new), "worker PID replaced")
    eventually(lambda: route_count(lab, "worker0.echo") == 1, "restarted worker registered")
    require(lab.echo("after-peer-restart"), "completed")

    stopped = operation("StopDomain", "peer_stop")
    assert stopped["status"] == "stopped" and stopped["was_running"] is True
    eventually(lambda: not has_running_pid(new), "replacement PID stopped")
    eventually(lambda: route_count(lab, "worker0.echo") == 0, "stopped route absent")
    require(lab.echo("after-peer-stop"), "target_invalid")
    require(lab.echo("unrelated-worker", target="worker1.echo"), "completed")
    assert has_running_pid(controller) and lab.p.poll() is None
    assert len({x["id"] for x in receipts.values()}) == 2
    return {"matched_observer": receipts, "old_pid": old, "replacement_pid": new,
            "surviving_controller_pid": controller, "unrelated_route_succeeded": True}
