"""Observe an owned SDK process's endpoint retirement across an isolated Kernel replacement."""
import json
from pathlib import Path
import secrets
import sys

from oracles.ledger import query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.sdk_restart_endpoint_retirement import retired
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "sdk_kernel_replacement_endpoints",
    "title": "Owned Kernel replacement retires old SDK endpoints and permits a fresh SDK",
    "families": ["A05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/endpoint_restart_probe.py",
                "oracles/ledger.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py",
                "scenarios/cases/sdk_restart_endpoint_retirement.py",
                "scenarios/common.py", "scenarios/terminal_delete_fixture.py",
                "oracles/transaction_fault.py", "scenarios/recovery_fixture.py", "oracles/recovery.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/endpoint_restart_probe.py"
    key = lab.root / "endpoint-label-key"
    role = "worker0"
    target = role + ".sample"
    spec = lab.root / "worker.json"
    lab.save(spec, {"domain_id": role, "command": sys.executable,
                   "working_dir": str(lab.root),
                   "args": [str(fixture), role, "fixed-spec", "--inspect-endpoint-lifetime"],
                   "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})

    def attach_and_capture():
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        pid = reply["data"]["pid"]
        def ready():
            code, result = lab.ctl("handlers", "--target", target, "--json")
            return result["data"]["handlers"] if code == 0 and result["data"]["count"] == 1 else None
        handler, = wait_for(ready, "owned SDK registered")
        receipt = require(lab.call(target, "Sample", {}), "completed")
        assert receipt["data"]["pid"] == pid and has_running_pid(pid)
        marker = lab.root / f"endpoint-private-{pid}.json"
        assigned = json.loads(marker.read_text(encoding="utf-8"))
        assert len(assigned) == len(set(assigned)) == 2
        assert all(not retired(path) for path in assigned)
        assert len(set(receipt["data"]["labels"])) == 2
        row = dict(receipt["data"], instance=handler["instance_id"], message_id=receipt["message_id"])
        return row, assigned, receipt

    def audit():
        return query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")

    try:
        key.write_bytes(secrets.token_bytes(32))
        old, old_paths, old_receipt = attach_and_capture()
        first = audit()
        assert len(first) == 1 and first[0][:3] == (old["message_id"], target, "completed")
        assert json.loads(first[0][3]) == old_receipt["data"]
        before = snapshot(lab.db)
        assert before["live"] == before["outbox"] == 0
        old_kernel = lab.p.pid
        assert has_running_pid(old["pid"]) and lab.p.poll() is None
        assert all(not retired(path) for path in old_paths)
        lab.save(lab.root / "pre-replacement.json", {"kernel_pid": old_kernel, "worker": old,
                                                    "endpoint_count": 2, "ledger": before})
        # Only the isolated controller-owned Kernel is stopped. No endpoint is opened,
        # old handle is not used, and no authentication or credentials are attempted.
        termination = abort_owned_kernel(lab, "owned fixture Kernel replacement after completed business")
        wait_for(lambda: not has_running_pid(old["pid"]) and all(retired(p) for p in old_paths),
                 "old worker and both OS transport objects retired")
        lab.save(lab.root / "retirement.json", {"old_worker_pid": old["pid"],
                                               "old_kernel_pid": old_kernel,
                                               "retired": [True, True],
                                               "old_worker_exited": True, "termination": termination})
        lab.start()
        assert lab.p.pid != old_kernel
        assert audit() == first
        rc, listing = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0 and listing["data"]["count"] == 0
        new, new_paths, new_receipt = attach_and_capture()
        assert new["pid"] != old["pid"] and new["message_id"] != old["message_id"]
        assert len(set(old_paths + new_paths)) == len(set(old["labels"] + new["labels"])) == 4
        assert all(retired(path) for path in old_paths)
        assert all(not retired(path) for path in new_paths)
        rows = audit()
        assert len(rows) == 2 and rows[0] == first[0]
        assert rows[1][:3] == (new["message_id"], target, "completed")
        assert json.loads(rows[1][3]) == new_receipt["data"]
        end = snapshot(lab.db)
        assert end["integrity"] == [("ok",)] and end["live"] == end["outbox"] == 0
        lab.save(lab.root / "endpoint-replacement.json",
                 {"old_kernel_pid": old_kernel, "new_kernel_pid": lab.p.pid, "old": old, "fresh": new,
                  "retired_count": 2, "fresh_count": 2, "ledger": end})
        return {"old_endpoints_gone": 2, "fresh_labels": 2, "business_receipts": 2,
                "termination": termination,
                "namespace_observer": "WaitNamedPipe" if sys.platform == "win32" else "proc_net_unix"}
    finally:
        key.unlink(missing_ok=True)
        for path in lab.root.glob("endpoint-private-*.json"):
            path.unlink()
