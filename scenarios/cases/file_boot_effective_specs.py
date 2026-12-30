"""Positive single and multiple preloaded domain boots through the public config entry."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require

CASE = {
    "id": "file_boot_effective_specs",
    "title": "Preloaded domains expose the exact effective startup specification",
    "families": ["A01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/file_boot_spec_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def running(pid):
    if sys.platform == "win32":
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return False
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            result = kernel.WaitForSingleObject(handle, 0)
            assert result in (0, 258), result
            return result == 258
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def run_boot(lab, label, names):
    config = lab.root / "boot.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/file_boot_spec_probe.py"
    specs = []
    for name in names:
        cwd = lab.root / (name + " workdir")
        cwd.mkdir()
        specs.append({"domain_id": name, "command": sys.executable, "working_dir": str(cwd),
                      "args": [str(fixture), name, str(lab.root), "two words", "", name + "-4242"],
                      "env": {"PYTHONPATH": str(lab.sdk), "LAB_BOOT_MARKER": label + ":" + name},
                      "auto_restart": False})
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": specs})
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    with (lab.root / "boot.log").open("wb") as log:
        lab.p = subprocess.Popen([str(lab.args.kernel), "--config", str(config), "--headless"],
                                 cwd=lab.root, env=lab.env, stdout=log, stderr=log, **flags)
    rows = []
    pids = []
    try:
        for spec in specs:
            name = spec["domain_id"]
            marker = lab.root / (name + "-startup.json")
            end = time.monotonic() + 15
            while not marker.is_file():
                assert lab.p.poll() is None and time.monotonic() < end, name
                time.sleep(.05)
            startup = json.loads(marker.read_bytes())
            pid = startup["pid"]
            pids.append(pid)
            assert pid != lab.p.pid and running(pid)
            assert startup["name"] == name
            assert Path(startup["command"]).samefile(spec["command"])
            assert Path(startup["working_dir"]).samefile(spec["working_dir"])
            assert startup["argv"] == spec["args"]
            assert startup["env"] == spec["env"]["LAB_BOOT_MARKER"]
            tag = label + "-" + name
            args = lab.call_args(name + ".inspect", "Inspect", {"tag": tag})
            while True:
                rc, result = lab.cli(*args, timeout=5)
                if rc == 0:
                    break
                assert lab.p.poll() is None and time.monotonic() < end, result
                time.sleep(.05)
            terminal = require((rc, result), "completed")
            mid = terminal["message_id"]
            answer = terminal["data"]
            assert mid and answer["message_id"] == mid
            route, = answer.pop("routes")
            assert route["domain_id"] == name and route["status"] == "Active" and route["instance_id"]
            expected = {"name": name, "pid": pid, "tag": tag, "message_id": mid}
            assert answer == expected == next(iter(jsonl(lab.root / (name + "-executions.jsonl"))))
            assert jsonl(lab.root / (name + "-executions.jsonl")) == [expected] and running(pid)
            assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
                (name + ".inspect", "completed")]
            rows.append({"domain": name, "instance_id": route["instance_id"], "message_id": mid})
        assert len(set(pids)) == len(names) and all(running(pid) for pid in pids)
        snap = snapshot(lab.db)
        assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
        assert not snap["duplicate_terminal"]
    finally:
        (lab.root / "fixture-release").touch()
        try:
            end = time.monotonic() + 8
            while any(running(pid) for pid in pids):
                assert time.monotonic() < end, "fixture did not exit after release"
                time.sleep(.05)
        finally:
            lab.close()
    return {"boot": label, "routes": rows, "child_processes": len(pids),
            "fields": ["command", "working_dir", "args", "env"]}


def run(lab):
    results = []
    for label, names in (("single", ("bootfirst",)), ("multiple", ("bootfirst", "bootsecond"))):
        instance = type(lab)(lab.args, lab.root / label, lab.sdk)
        results.append(run_boot(instance, label, names))
    return {"samples": results}
