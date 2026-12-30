"""Observe Linux process-group guard startup for one ordinary owned domain."""
import json
import os
import select
import subprocess
from pathlib import Path

from oracles.ledger import executions, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {"id": "linux_group_guard_positive", "title": "Linux guard is present after domain admission",
        "families": ["J12"], "scope": "partial family sample", "platforms": ["linux"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                    "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"]}


def members(sid):
    result = subprocess.run(["ps", "-s", str(sid), "-o", "pid=,pgid=,sid=,stat="],
                            capture_output=True, text=True, timeout=3)
    if result.returncode == 1 and not result.stdout.strip():
        return []
    result.check_returncode()
    rows = []
    for line in result.stdout.splitlines():
        pid, pgid, session, status = line.split()
        rows.append({"pid": int(pid), "pgid": int(pgid), "sid": int(session), "state": status})
    return rows


def run(lab):
    _, attached = lab.attach("worker0", "guarded")
    leader = attached["data"]["pid"]
    assert leader != lab.p.pid and leader != os.getpid()
    rows = members(leader)
    own, = [r for r in rows if r["pid"] == leader]
    assert own["sid"] == own["pgid"] == leader and not own["state"].startswith("Z")
    guard, = [r for r in rows if r["pid"] != leader and r["pgid"] != leader and not r["state"].startswith("Z")]
    assert guard["sid"] == leader
    assert Path(f"/proc/{guard['pid']}/exe").samefile(lab.args.kernel)
    assert Path(f"/proc/{leader}/exe").samefile(os.sys.executable)
    lab.save(lab.root / "guard-started.json", {"leader": leader, "guard": guard["pid"], "members": rows,
             "guard_matches_frozen_executable": True, "worker_matches_python": True})
    fds = [os.pidfd_open(pid) for pid in (leader, guard["pid"])]
    try:
        assert all(not select.select([fd], [], [], 0)[0] for fd in fds)
        lab.attach("worker1", "peer")
        old = require(lab.echo("guarded", target="worker0.echo"), "completed")
        peer_before = require(lab.echo("peer-before", target="worker1.echo"), "completed")
        rc, result = lab.ctl("detach", "worker0")
        assert rc == 0, result
        lab.names.remove("worker0")
        wait_for(lambda: all(select.select([fd], [], [], 0)[0] for fd in fds), "owned leader and guard exited")
        remaining = members(leader)
        assert not any(not row["state"].startswith("Z") for row in remaining), remaining
        rc, routes = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and routes["data"]["count"] == 0
        peer_after = require(lab.echo("peer-after", target="worker1.echo"), "completed")
        receipts = (old, peer_before, peer_after)
        observed = executions(lab.root)
        assert len(observed) == 3 and {x["message_id"] for x in observed} == {x["message_id"] for x in receipts}
        for r in receipts:
            audit, = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (r["message_id"],))
            assert audit[0] == "completed" and json.loads(audit[1]) == r["data"]
        final = snapshot(lab.db)
        assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0
        lab.save(lab.root / "guard-cleanup.json", {"leader_exited": True, "guard_exited": True,
                 "remaining_session_members": remaining, "receipts": receipts})
        return {"guard_ready_member_observed": True, "leader_exited": True, "guard_exited": True,
                "peer_continued": True, "completed": 3, "initialization_failure_injected": False}
    finally:
        for fd in fds:
            os.close(fd)