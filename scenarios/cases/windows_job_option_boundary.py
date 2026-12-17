"""Observe the documented Windows Job option without treating it as a crash guarantee."""
import ctypes
import json
import os
import select
import sys
import time
from ctypes import wintypes
from pathlib import Path

from scenarios.common import require

CASE = {
    "id": "windows_job_option_boundary",
    "title": "Windows Job opt-out is scoped to the domain; Linux keeps its normal group",
    "families": ["J13"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/job_option_probe.py",
                "scenarios/common.py"],
}


def windows_api():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, result, args in (
        ("OpenProcess", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)),
        ("IsProcessInJob", wintypes.BOOL, (wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL))),
        ("WaitForSingleObject", wintypes.DWORD, (wintypes.HANDLE, wintypes.DWORD)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
    ):
        function = getattr(api, name)
        function.restype, function.argtypes = result, args
    return api


def run(lab):
    windows = sys.platform == "win32"
    if windows:
        win = windows_api()

        def opened(pid):
            handle = win.OpenProcess(0x101000, False, pid)  # synchronize + limited read-only query
            if not handle:
                raise ctypes.WinError(ctypes.get_last_error())
            return handle

        def membership(handle):
            out = wintypes.BOOL()
            if not win.IsProcessInJob(handle, None, ctypes.byref(out)):
                raise ctypes.WinError(ctypes.get_last_error())
            return bool(out.value)

        def exited(handle, ms):
            result = win.WaitForSingleObject(handle, ms)
            if result not in (0, 258):
                raise ctypes.WinError(ctypes.get_last_error())
            return result == 0

        close = win.CloseHandle
        kernel_handle = opened(lab.p.pid)
        try:
            outer_before = membership(kernel_handle)
        finally:
            close(kernel_handle)
    else:
        opened, close = os.pidfd_open, os.close

        def exited(handle, ms):
            events = select.poll()
            events.register(handle, select.POLLIN)
            return bool(events.poll(ms))

        outer_before = None

    results = {}
    lab.attach("worker0")
    for role, option in (("defaultjob", None), ("nojob", False)):
        spec = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                "args": [str(Path(__file__).resolve().parents[2] / "domains/python/job_option_probe.py"),
                         role, str(lab.root), str(lab.p.pid)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
        if option is not None:
            spec["windows_job"] = option
        spec_path = lab.root / (role + "-spec.json")
        lab.save(spec_path, spec)
        rc, reply = lab.ctl("attach", "--spec", str(spec_path))
        if rc:
            raise RuntimeError(f"fixture attach failed: {reply}")
        lab.names.add(role)
        tree_path = lab.root / (role + "-tree.json")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status, q = lab.ctl("handlers", "--target", role + ".probe", "--json")
            if status == 0 and q["data"]["count"] == 1 and tree_path.is_file():
                break
            time.sleep(.05)
        else:
            raise RuntimeError("fixture not ready")
        tree = json.loads(tree_path.read_bytes())
        reported = require(lab.call(role + ".probe", "Probe", {}), "completed")["data"]
        assert tree == reported["tree"]
        parent, child = tree["parent"], tree["child"]
        assert parent == reply["data"]["pid"] and len({parent, child, lab.p.pid}) == 3
        handles = []
        try:
            for pid in (parent, child):
                handles.append(opened(pid))
            assert not any(exited(h, 0) for h in handles)
            if windows:
                native = [membership(h) for h in handles]
            else:
                native = [(os.getpgid(pid), os.getsid(pid)) for pid in (parent, child)]
                assert native == [(parent, parent)] * 2 and os.getpgid(lab.p.pid) != parent
                assert int(Path(f"/proc/{child}/stat").read_text().rsplit(")", 1)[1].split()[1]) == parent
            assert lab.ctl("detach", role)[0] == 0
            lab.names.remove(role)
            assert all(exited(h, 2000) for h in handles), role
            require(lab.call(role + ".probe", "Probe", {}), "target_invalid")
            results[role] = {"option": option, "native": native, "job_membership": reported["job"],
                             "exited_before_cleanup": True}
        finally:
            for h in handles:
                close(h)
        require(lab.echo("unrelated-after-" + role), "completed")
    if windows:
        kernel_handle = opened(lab.p.pid)
        try:
            assert membership(kernel_handle) == outer_before
        finally:
            close(kernel_handle)
        default = results["defaultjob"]
        optout = results["nojob"]
        nested_control = {"owns_self": True, "owns_child": True, "contains_kernel": False}
        if default["native"] != [True, True] or default["job_membership"] != nested_control:
            raise RuntimeError(f"default positive control did not prove an independent Job: {default}")
        if outer_before:
            assert optout["native"] == [True, True], results
            assert optout["job_membership"] == dict(nested_control, contains_kernel=True), results
        else:
            assert optout["native"] == [False, False], results
    evidence = {"kernel_in_outer_job": outer_before, "samples": results,
                "shutdown": "explicit_detach", "crash_guarantee_claimed": False}
    lab.save(lab.root / "native-job-option.json", evidence)
    return evidence
