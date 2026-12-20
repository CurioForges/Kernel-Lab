"""Verify one Windows Job descendant after an isolated kernel exits abruptly."""
import ctypes
import json
from ctypes import wintypes
from pathlib import Path
import sys
import time

import psutil

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.windows_job_option_boundary import windows_api
from scenarios.common import require

CASE = {
    "id": "windows_job_owner_exit", "title": "Windows Job reaps a domain and its child when its kernel exits",
    "families": ["J12"], "scope": "partial family sample", "platforms": ["windows"],
    "sources": ["controller/lab.py", "domains/python/job_option_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/cases/rolling_generation_contracts.py",
                "scenarios/cases/windows_job_option_boundary.py", "scenarios/common.py"],
}


def run(lab):
    role = "jobexit"
    old = lab.p
    assert old.poll() is None
    spec = lab.root / "jobexit-spec.json"
    tree_file = lab.root / "jobexit-tree.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/job_option_probe.py"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), role, str(lab.root), str(old.pid)], "windows_job": True,
                    "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    rc, attach = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, attach
    lab.names.add(role)
    wait_for(lambda: tree_file.exists() and lab.ctl("handlers", "--target", role + ".probe", "--json")[1]
             .get("data", {}).get("count") == 1, "Windows Job fixture readiness")
    before = require(lab.call(role + ".probe", "Probe", {}), "completed")
    tree = json.loads(tree_file.read_bytes())
    parent, child = tree["parent"], tree["child"]
    assert len({parent, child, old.pid}) == 3 and parent == attach["data"]["pid"]
    assert before["data"] == {"tree": tree, "job": {"owns_self": True, "owns_child": True, "contains_kernel": False}}
    assert psutil.Process(child).ppid() == parent
    win = windows_api()
    handles = []
    try:
        for pid in (parent, child):
            h = win.OpenProcess(0x101000, False, pid)
            if not h:
                raise ctypes.WinError(ctypes.get_last_error())
            handles.append(h)
            belongs = wintypes.BOOL()
            assert win.IsProcessInJob(h, None, ctypes.byref(belongs)) and belongs.value
            assert win.WaitForSingleObject(h, 0) == 258
        # Kill only the exact owned Popen object. No detach or helper-side signal to descendants.
        start = time.monotonic_ns()
        old.kill()
        exit_code = old.wait(timeout=5)
        assert exit_code != 0
        states = [win.WaitForSingleObject(h, 2000) for h in handles]
        elapsed = (time.monotonic_ns() - start) // 1_000_000
        lab.save(lab.root / "owned-job-exit.json", {"owner_pid": old.pid, "owner_exit": exit_code,
                 "tree": tree, "live_before": [True, True], "job_membership": [True, True],
                 "signaled_after": states, "milliseconds_since_kill": elapsed,
                 "probe_id": before["message_id"]})
        assert states == [0, 0] and elapsed <= 5000
    finally:
        for h in handles:
            win.CloseHandle(h)
    lab.start()
    assert lab.p.pid != old.pid and lab.ctl("list")[1]["data"]["domains"] == []
    lab.attach("worker0")
    after = require(lab.echo("after-job-owner-exit"), "completed")
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (after["message_id"],)) == [("completed",)]
    lab.save(lab.root / "job-owner-restart.json", {"new_pid": lab.p.pid, "recovery_id": after["message_id"]})
    return {"descendants": 1, "owned_handles_signaled": len(states), "restarted_normal_business": True}

