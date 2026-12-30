"""Attribute a normal business route to its real SDK owner before and after detach."""
from oracles.ledger import executions, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "domain_route_owner", "title": "Public route ownership follows actual SDK domain registration",
    "families": ["A04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"],
}

def run(lab):
    def discovery(role):
        rc, out = lab.ctl("handlers", "--target", role + ".echo", "--view", "directory", "--json")
        assert rc == 0 and out["ok"], out
        return out["data"]["handlers"]

    roles = ("worker0", "worker1")
    active_ids = {}
    for role in roles:
        rc, attached = lab.attach(role, "normal-owner")
        assert rc == 0 and attached["data"]["pid"] > 0
        row, = discovery(role)
        assert (row["domain"], row["target"], row["status"], row["message_types"]) == (
            role, role + ".echo", "active", ["Echo"])
        active_ids[role] = row["instance_id"]
    assert all(active_ids.values()) and len(set(active_ids.values())) == 2

    effects = {}
    for tag, role in (("first-owner", "worker0"), ("other-owner", "worker1")):
        rep = require(lab.echo(tag, target=role + ".echo"), "completed")
        assert rep["data"] == {"id": tag, "role": role, "generation": "normal-owner"}
        effects[tag] = (role, rep["message_id"])

    rc, out = lab.ctl("detach", "worker0")
    assert rc == 0 and out["ok"], out
    lab.names.remove("worker0")
    wait_for(lambda: not discovery("worker0"), "detached route no longer appears")
    require(lab.echo("after-detach", target="worker0.echo"), "target_invalid")
    retained, = discovery("worker1")
    assert retained["instance_id"] == active_ids["worker1"] and retained["domain"] == "worker1"
    rep = require(lab.echo("unaffected-owner", target="worker1.echo"), "completed")
    assert rep["data"] == {"id": "unaffected-owner", "role": "worker1", "generation": "normal-owner"}
    effects["unaffected-owner"] = ("worker1", rep["message_id"])
    assert len({mid for _, mid in effects.values()}) == 3
    rows = executions(lab.root)
    assert len(rows) == 3 and {row["id"]: (row["role"], row["message_id"]) for row in rows} == effects
    for role, mid in effects.values():
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            (role + ".echo", "completed")]
    ledger = snapshot(lab.db)
    assert ledger["live"] == ledger["outbox"] == 0 and not ledger["duplicate_terminal"]
    return {"public_active_instances": active_ids, "effects": effects,
            "inactive_route_absent": True, "inactive_call_status": "target_invalid", "cross_owner_executions": 0}
