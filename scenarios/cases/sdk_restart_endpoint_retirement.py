"""Retire one real SDK endpoint pair during an ordinary domain restart."""
import json
import os
from pathlib import Path
import secrets
import sys

from oracles.ledger import query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require


CASE = {
    "id": "sdk_restart_endpoint_retirement",
    "title": "Domain restart retires old SDK endpoints and registers fresh ones",
    "families": ["A05"],
    "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/endpoint_restart_probe.py",
                "domains/python/lifecycle_action_probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def retired(path):
    if os.name != "nt":
        with open("/proc/net/unix", encoding="utf-8") as sockets:
            return all(line.rstrip().split(maxsplit=7)[-1] != path for line in sockets)
    import ctypes
    import ctypes.wintypes as types
    wait = ctypes.WinDLL("kernel32", use_last_error=True).WaitNamedPipeW
    wait.argtypes = [types.LPCWSTR, types.DWORD]
    wait.restype = types.BOOL
    ctypes.set_last_error(0)
    # No connection is opened. Timeout/busy does not prove retirement.
    return not wait(path, 10) and ctypes.get_last_error() == 2


def run(lab):
    fixtures = Path(__file__).resolve().parents[2] / "domains/python"

    def attach(role, file, args):
        spec = lab.root / f"{role}.json"
        lab.save(spec, {"domain_id": role, "command": sys.executable,
                        "working_dir": str(lab.root), "args": [str(fixtures / file), *args],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, result = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, result
        lab.names.add(role)

    def handlers(target):
        rc, result = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0, result
        return result["data"]["handlers"]

    def capture():
        wait_for(lambda: len(handlers("worker0.sample")) == 1, "SDK probe ready")
        handler, = handlers("worker0.sample")
        receipt = require(lab.call("worker0.sample", "Sample", {}), "completed")
        row = dict(receipt["data"], instance=handler["instance_id"], message_id=receipt["message_id"])
        marker = lab.root / f'endpoint-private-{row["pid"]}.json'
        assigned = json.loads(marker.read_text(encoding="utf-8"))
        assert len(assigned) == len(set(assigned)) == 2
        assert all(not retired(path) for path in assigned)
        assert query(lab.db, "SELECT status FROM audit WHERE message_id=?",
                     (row["message_id"],)) == [("completed",)]
        return row, assigned

    k = lab.root / "endpoint-label-key"
    try:
        k.write_bytes(secrets.token_bytes(32))
        attach("manager", "lifecycle_action_probe.py", [])
        wait_for(lambda: len(handlers("manager.action")) == 1, "manager ready")
        attach("worker0", "endpoint_restart_probe.py", ["worker0", "fixed-spec", "--inspect-endpoint-lifetime"])
        old, old_paths = capture()
        action = require(lab.call("manager.action", "Action", {"domain": "worker0", "op": "restart"}),
                         "completed")
        assert action["data"]["status"] == "completed"
        assert action["data"]["result"]["status"] == "restarted"
        wait_for(lambda: not has_running_pid(old["pid"]) and all(retired(p) for p in old_paths),
                 "old SDK endpoints retired")
        new, new_paths = capture()
        assert new["pid"] != old["pid"] and new["instance"] > old["instance"]
        assert new["generation"] == old["generation"] == "fixed-spec"
        assert len(set(old_paths + new_paths)) == len(set(old["labels"] + new["labels"])) == 4
        assert all(retired(p) for p in old_paths)
        lab.save(lab.root / "endpoint-retirement.json",
                 {"old": old, "fresh": new, "retired_count": 2, "restart_message": action["message_id"]})
        return {"old_endpoints_gone": 2, "fresh_labels": 2, "business_receipts": 2,
                "namespace_observer": "WaitNamedPipe" if os.name == "nt" else "proc_net_unix"}
    finally:
        k.unlink(missing_ok=True)
        for raw in lab.root.glob("endpoint-private-*.json"):
            raw.unlink()
