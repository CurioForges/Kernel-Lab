"""Verify an ordinarily running, lab-owned original process group after host exit."""
import json
import os
import signal
import sys
import time
from pathlib import Path

from oracles.ledger import snapshot
from scenarios.cases.process_group_crash import exited, state
from scenarios.common import require

CASE = {
    "id": "process_group_running_exit",
    "title": "Linux running original process group reclaimed after host exit",
    "families": ["J12"],
    "scope": "partial family sample",
    "platforms": ["linux"],
    "sources": ["controller/lab.py", "domains/python/group_probe.py",
                "domains/python/probe.py", "scenarios/cases/process_group_crash.py",
                "oracles/process_group.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/group_probe.py"
    spec = lab.root / "group.json"
    lab.save(spec, {"domain_id": "group", "command": sys.executable,
                    "working_dir": str(lab.root), "args": [str(fixture), str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add("group")
    deadline = time.monotonic() + 10
    marker = lab.root / "group-executions.jsonl"
    while not marker.is_file():
        assert time.monotonic() < deadline, "fixture did not start"
        time.sleep(.05)
    info = json.loads(marker.read_text())
    parent, child, witness, group = (info[k] for k in ("parent", "child", "witness", "group"))
    members = (parent, child, witness)
    assert reply["data"]["pid"] == parent == group and group > 1 and group != os.getpgrp()
    assert len(set(members)) == 3
    fds = {}
    try:
        for pid in members:
            fd = os.pidfd_open(pid)
            # Do not retain a cleanup authority until this is positively
            # identified as an owned fixture process.
            observed = state(pid)
            if (exited(fd) or observed["group"] != group or observed["session"] != group
                    or (pid != parent and observed["ppid"] != parent)
                    or str(lab.root).encode() not in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")):
                os.close(fd)
                raise RuntimeError("fixture process identity mismatch")
            fds[pid] = fd
        rc, view = lab.ctl("handlers", "--target", "group.probe", "--json")
        deadline = time.monotonic() + 10
        while rc != 0 or view.get("data", {}).get("count") != 1:
            assert time.monotonic() < deadline, view
            time.sleep(.05)
            rc, view = lab.ctl("handlers", "--target", "group.probe", "--json")
        first = require(lab.call("group.probe", "Probe", {}), "completed")
        assert first["data"]["pid"] == parent
        states = {pid: state(pid) for pid in members}
        assert all(not exited(fds[pid]) and states[pid]["state"] in ("R", "S", "D")
                   and states[pid]["group"] == states[pid]["session"] == group for pid in members)
        assert all(states[pid]["ppid"] == parent for pid in (child, witness))
        lab.save(lab.root / "before-crash.json", {"identities": info, "states": states,
                 "pidfds_live": True, "receipt": first})
        # Only the isolated Lab host is terminated: no prior signal is sent
        # to the ordinary running group.
        lab.kill("kernel crash with normally running original group")
        deadline = time.monotonic() + 10
        while not all(exited(fd) for fd in fds.values()) and time.monotonic() < deadline:
            time.sleep(.05)
        exits = {pid: exited(fd) for pid, fd in fds.items()}
        lab.save(lab.root / "recovery-checks.json", {"exits": exits})
        assert all(exits.values()), "original process survived host exit"
    finally:
        for fd in fds.values():
            try:
                if not exited(fd):
                    signal.pidfd_send_signal(fd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            finally:
                os.close(fd)
    lab.start()
    lab.attach("worker0")
    second = require(lab.echo("after-running-group-crash"), "completed")
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
    assert not snap["duplicate_terminal"] and first["message_id"] != second["message_id"]
    lab.save(lab.root / "business-receipts.json", [first, second])
    return {"members": len(members), "original_group_running": True,
            "original_handles_exited": len(exits), "ledger": snap}
