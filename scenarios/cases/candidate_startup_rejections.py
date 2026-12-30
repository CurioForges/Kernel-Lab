"""Rejected candidates do not replace healthy routing or leave their supervised process running."""
import ctypes
import os
import sys
import time
from pathlib import Path

from oracles.ledger import executions
from scenarios.common import require

CASE = {
    "id": "candidate_startup_rejections", "title": "Failed spawn, registration and startup handshake preserve the old generation",
    "families": ["J02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/candidate_startup_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def has_running_pid(pid):
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        # A zombie has already exited; this test observes process exit, not PID reuse/reaping internals.
        try:
            status = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[0]
        except FileNotFoundError:
            return False
        return status != "Z"
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE, no mutation.
    if not handle:
        if ctypes.get_last_error() == 87:  # No such PID.
            return False
        raise OSError(f"could not observe candidate process (Win32 {ctypes.get_last_error()})")
    try:
        state = kernel.WaitForSingleObject(handle, 0)
        if state == 0:
            return False
        if state == 258:
            return True
        raise OSError(f"unexpected candidate process wait state {state}")
    finally:
        kernel.CloseHandle(handle)


def run(lab):
    lab.attach("worker0")

    def instance():
        rc, result = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and result["data"]["count"] == 1, result
        return result["data"]["handlers"][0]["instance_id"]

    orig = instance()
    expected = ("missing", "immediate", "bad-registration", "start-error", "withheld-ready")
    results = {}
    for mode in expected:
        path = lab.root / f"startup-{mode}.json"
        script = Path(__file__).resolve().parents[2] / "domains/python/candidate_startup_probe.py"
        command = str(lab.root / "nonexistent-kernel-lab-candidate") if mode == "missing" else sys.executable
        lab.save(path, {"domain_id": "worker0", "command": command, "working_dir": str(lab.root),
                        "args": [str(script), mode, str(lab.root)],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("update", "worker0", "--spec", str(path), "--timeout-ms", "5500")
        assert rc != 0 and reply.get("error") == "update_failed", (mode, reply)
        assert instance() == orig
        candidate = lab.root / f"candidate-{mode}.pid"
        entered = (lab.root / f"entered-{mode}").exists()
        if mode == "missing":
            assert not candidate.exists() and not entered
        else:
            assert candidate.exists(), (mode, reply)
            pid = int(candidate.read_text())
            deadline = time.monotonic() + 5
            while has_running_pid(pid) and time.monotonic() < deadline:
                time.sleep(.05)
            assert not has_running_pid(pid), (mode, pid, reply)
            assert entered == (mode in {"start-error", "withheld-ready"}), (mode, reply)
        result = require(lab.echo("after-" + mode), "completed")
        assert result["data"]["generation"] == "old", result
        results[mode] = {"error": reply["error"], "entered_start": entered,
                         "spawned": candidate.exists(), "old_instance": orig}
    assert [r["id"] for r in executions(lab.root)] == ["after-" + mode for mode in expected]
    return {"failed_candidates": results, "last_live_generation": instance()}
