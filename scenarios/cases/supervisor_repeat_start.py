"""Observe sequential repeated public Start with its saved specification."""
import sys
import time
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "supervisor_repeat_start", "title": "Explicit repeated Start replaces one target generation per call",
    "families": ["J01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/lifecycle_action_probe.py",
                "oracles/ledger.py", "scenarios/common.py",
                "scenarios/cases/candidate_startup_rejections.py"],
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

    def domains():
        rc, reply = lab.ctl("list")
        assert rc == 0
        return {r["domain_id"]: r for r in reply["data"]["domains"]}

    snapshots = {}
    results = {}

    def active(label, prior=None):
        row = ready("worker0.echo")
        worker = domains()["worker0"]
        pid = worker["pid"]
        assert worker["status"].lower() == "active" and has_running_pid(pid)
        if prior is not None:
            assert pid != prior["pid"] and row["instance_id"] > prior["instance"]
        value = {"pid": pid, "instance": row["instance_id"]}
        snapshots[label] = value
        return value

    def gone(pid):
        end = time.monotonic() + 5
        while has_running_pid(pid) and time.monotonic() < end:
            time.sleep(.04)
        assert not has_running_pid(pid), pid

    def echo(label, status="completed"):
        reply = require(lab.echo(label), status)
        results[label] = reply
        return reply

    ready("manager.action")
    ready("manager.action")
    lab.attach("worker0")
    initial = active("initial")
    lab.attach("worker1")
    peer_route = ready("worker1.echo")["instance_id"]
    peer_pid = domains()["worker1"]["pid"]
    assert echo("before-first-start")["data"]["id"] == "before-first-start"

    starts, peers = [], []
    previous = initial
    for label in ("first-start", "second-start"):
        reply = require(lab.call("manager.action", "Action", {"op": "start", "domain": "worker0"}), "completed")
        now = active(label, previous)
        assert reply["data"] == {"status": "completed", "result": {
            "domain_id": "worker0", "pid": now["pid"], "status": "started"}}, reply
        gone(previous["pid"])
        assert domains()["worker1"]["pid"] == peer_pid and has_running_pid(peer_pid)
        assert ready("worker1.echo")["instance_id"] == peer_route
        assert echo(label)["data"]["id"] == label
        peer_reply = require(lab.echo("peer-" + label, target="worker1.echo"), "completed")
        assert peer_reply["data"]["id"] == "peer-" + label
        starts.append(reply)
        peers.append(peer_reply)
        previous = now
    assert len({v["pid"] for v in snapshots.values()}) == 3
    assert len({v["instance"] for v in snapshots.values()}) == 3
    for label, reply in results.items():
        assert query(lab.db, "select target,status from audit where message_id=?", (reply["message_id"],)) == [
            ("worker0.echo", "completed")]
    assert [(x["id"], x["message_id"]) for x in executions(lab.root) if x["role"] == "worker0"] == [
        (label, r["message_id"]) for label, r in results.items()]
    assert [(x["id"], x["message_id"]) for x in executions(lab.root) if x["role"] == "worker1"] == [
        (r["data"]["id"], r["message_id"]) for r in peers]
    lab.save(lab.root / "repeat-start-witness.json", {"snapshots": snapshots, "starts": starts,
             "peer_pid": peer_pid, "peer_instance": peer_route})
    return {"starts": 2, "distinct_target_generations": 3, "unaffected_peer": True}
