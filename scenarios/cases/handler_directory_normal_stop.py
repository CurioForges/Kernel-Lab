"""Compare the documented directory projection across a normal worker stop/start."""
import sys
from pathlib import Path
from oracles.ledger import executions, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "handler_directory_normal_stop",
    "title": "Directory include_inactive across normal supervisor stop and start",
    "families": ["B09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/discovery_client.py",
                "domains/python/lifecycle_action_probe.py", "oracles/ledger.py", "scenarios/common.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}

def run(lab):
    root = Path(__file__).resolve().parents[2]
    for name, fixture, handler, args in (
        ("inventory", "discovery_client.py", "inspect", ["inventory"]),
        ("manager", "lifecycle_action_probe.py", "action", [])):
        path = lab.root / (name + ".json")
        lab.save(path, {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(root / "domains/python" / fixture), *args],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(path))[0] == 0
        lab.names.add(name)
        wait_for(lambda: lab.ctl("handlers", "--target", name + "." + handler, "--json")[1]
                 .get("data", {}).get("count") == 1, name + " ready")
    lab.attach("worker0")
    records = []
    def directory(phase, flag, expected):
        filters = {"view":"directory", "scope":"business", "target":"worker0.echo",
                   "include_inactive":flag}
        outer = require(lab.call("inventory.inspect", "Inspect", filters), "completed")
        assert outer["data"]["status"] == "completed"
        cat = outer["data"]["data"]
        assert cat["routes"] == expected and cat["count"] == len(expected)
        assert [row["target"] for row in cat["handlers"]] == expected
        assert all("contract" not in row and row["kind"] == "business" for row in cat["handlers"])
        records.append({"phase":phase,"include_inactive":flag,"message_id":outer["message_id"],"catalog":cat})
        return cat
    a = directory("active", False, ["worker0.echo"])
    assert a == directory("active", True, ["worker0.echo"])
    assert a["handlers"][0]["status"] == "active"
    old = a["handlers"][0]["instance_id"]
    first = require(lab.echo("before-stop"), "completed")
    stopped = require(lab.call("manager.action", "Action", {"domain":"worker0","op":"stop"}), "completed")
    assert stopped["data"]["status"] == "completed"
    assert stopped["data"]["result"]["was_running"] is True
    status = next(x for x in lab.ctl("list")[1]["data"]["domains"] if x["domain_id"] == "worker0")
    assert status["status"] == "stopped" and status["pid"] is None
    # Stop removes the live registration. include_inactive does not invent a stale contract.
    empty = directory("stopped", False, [])
    assert empty == directory("stopped", True, [])
    started = require(lab.call("manager.action", "Action", {"domain":"worker0","op":"start"}), "completed")
    assert started["data"]["status"] == "completed"
    assert started["data"]["result"]["status"] == "started"
    wait_for(lambda: lab.ctl("handlers", "--target", "worker0.echo", "--json")[1]
             .get("data", {}).get("count") == 1, "new generation ready")
    b = directory("started", False, ["worker0.echo"])
    assert b == directory("started", True, ["worker0.echo"])
    assert b["handlers"][0]["status"] == "active" and b["handlers"][0]["instance_id"] != old
    second = require(lab.echo("after-start"), "completed")
    assert [(x["id"],x["message_id"]) for x in executions(lab.root)] == [
        ("before-stop",first["message_id"]),("after-start",second["message_id"])]
    for r in records:
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?",(r["message_id"],)) == [
            ("inventory.inspect","completed")]
    lab.save(lab.root / "directory-stop-start.json", {"records":records,"stopped":status,
            "controls":[first,second],"actions":[stopped,started]})
    return {"catalog_queries":6,"normal_stop":True,"fresh_generation":True,"business_controls":2,
            "retired_contract_present":False}
