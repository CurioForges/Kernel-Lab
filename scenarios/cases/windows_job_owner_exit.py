"""Verify one Windows Job descendant after an isolated kernel exits abruptly."""
import ctypes
import json
from ctypes import wintypes
from pathlib import Path
import sys
import time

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
    return run_job_exit(lab, 1)


def run_job_exit(lab, child_count):
    role = "jobexit"
    old = lab.p
    assert old.poll() is None
    spec = lab.root / "jobexit-spec.json"
    tree_file = lab.root / "jobexit-tree.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/job_option_probe.py"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), role, str(lab.root), str(old.pid), str(child_count)], "windows_job": True,
                    "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    rc, attach = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, attach
    lab.names.add(role)
    wait_for(lambda: tree_file.exists() and lab.ctl("handlers", "--target", role + ".probe", "--json")[1]
             .get("data", {}).get("count") == 1, "Windows Job fixture readiness")
    before = require(lab.call(role + ".probe", "Probe", {}), "completed")
    tree = json.loads(tree_file.read_bytes())
    parent, child = tree["parent"], tree["child"]
    pids = [parent, child, *tree.get("siblings", [])]
    assert len(pids) == child_count + 1 and len({*pids, old.pid}) == child_count + 2
    assert parent == attach["data"]["pid"]
    expected = {"owns_self": True, "owns_child": True, "contains_kernel": False}
    if child_count > 1:
        expected["owns_siblings"] = [True] * (child_count - 1)
    assert before["data"] == {"tree": tree, "job": expected}
    win = windows_api()
    handles = []
    try:
        for pid in pids:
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
                 "tree": tree, "live_before": [True] * len(handles), "job_membership": [True] * len(handles),
                 "signaled_after": states, "milliseconds_since_kill": elapsed,
                 "probe_id": before["message_id"]})
        assert states == [0] * len(handles) and elapsed <= 5000
    finally:
        for h in handles:
            win.CloseHandle(h)
    lab.start()
    assert lab.p.pid != old.pid and lab.ctl("list")[1]["data"]["domains"] == []
    lab.attach("worker0")
    after = require(lab.echo("after-job-owner-exit"), "completed")
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (after["message_id"],)) == [("completed",)]
    lab.save(lab.root / "job-owner-restart.json", {"new_pid": lab.p.pid, "recovery_id": after["message_id"]})
    return {"descendants": child_count, "owned_handles_signaled": len(states), "restarted_normal_business": True}

