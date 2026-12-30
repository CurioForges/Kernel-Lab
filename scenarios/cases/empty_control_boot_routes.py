"""Witness the empty control boot and first dynamic registration in an isolated host."""
from oracles.ledger import executions, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "empty_control_boot_routes", "title": "Empty controlled boot and first live SDK route",
    "families": ["A01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    owner, target = "worker0", "worker0.echo"
    c4root = lab.root / "objects"

    def domains():
        rc, reply = lab.ctl("snapshot")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]

    def route():
        rc, reply = lab.ctl("handlers", "--target", target, "--view", "directory", "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]["handlers"]

    rc, pong = lab.ctl("ping")
    assert rc == 0 and pong["ok"] and pong["data"]["pong"] is True and lab.p.poll() is None, pong
    assert c4root.resolve().parent == lab.root.resolve()
    root_present_at_ping = c4root.is_dir()
    before = domains()
    assert before["domains"] == [] and not before["routes"]
    assert route() == [] and executions(lab.root) == []
    assert query(lab.db, "SELECT message_id FROM audit WHERE target=?", (target,)) == []
    attach_rc, attached = lab.attach(owner, "first-dynamic")
    assert attach_rc == 0, attached
    declared_pid = attached["data"]["pid"]
    assert type(declared_pid) is int and declared_pid > 0 and declared_pid != lab.p.pid
    row, = wait_for(route, "first SDK route")
    active, = domains()["domains"]
    assert active["domain_id"] == owner and active["pid"] == declared_pid
    assert row["instance_id"] and target in active["routes"]
    marker = "dynamic-first-ready"
    reply = require(lab.echo(marker), "completed")
    mid = reply["message_id"]
    assert mid and reply["data"] == {"id": marker, "role": owner, "generation": "first-dynamic"}
    assert executions(lab.root) == [{"id": marker, "role": owner, "generation": "first-dynamic",
                                     "message_id": mid, "mode": "echo"}]
    assert query(lab.db, "SELECT message_id,status FROM audit WHERE target=?", (target,)) == [(mid, "completed")]
    rc, detached = lab.ctl("detach", owner)
    assert rc == 0 and detached["ok"], detached
    lab.names.remove(owner)
    assert wait_for(lambda: not domains()["domains"] and not domains()["routes"] and not route(),
                    "first route removed")
    ledger = snapshot(lab.db)
    assert ledger["live"] == ledger["outbox"] == 0 and not ledger["duplicate_terminal"]
    return {"entry": "control_zero_domains", "ping": True, "root_present_at_ping": root_present_at_ping,
            "before": {"domains": 0, "matching_routes": 0},
            "ready": {"domains": 1, "matching_routes": 1, "instance_id": row["instance_id"],
                      "message_id": mid, "handler_executions": 1, "terminal_rows": 1},
            "after_detach": {"domains": 0, "matching_routes": 0}}
