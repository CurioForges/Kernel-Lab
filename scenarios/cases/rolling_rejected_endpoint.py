"""Check OS process and endpoint cleanup after gated SDK startup rejection."""
import errno
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "rolling_rejected_endpoint", "title": "Rejected rolling candidate releases a real listening endpoint",
    "families": ["J02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/rolling_endpoint_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    lab.attach("worker0")
    def active():
        rc, result = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and result["data"]["count"] == 1, result
        row, = result["data"]["handlers"]
        assert row["status"] == "active"
        return row["instance_id"]

    def bind(port):
        with socket.socket() as candidate:
            if os.name == "nt":
                candidate.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                candidate.bind(("127.0.0.1", port))
                candidate.listen()
                return 0
            except OSError as exc:
                return exc.winerror if os.name == "nt" else exc.errno

    old = active()
    before = require(lab.echo("before-endpoint-reject"), "completed")
    spec = lab.root / "endpoint-candidate.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/rolling_endpoint_probe.py"
    lab.save(spec, {"domain_id": "worker0", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    marker = lab.root / "rejected-endpoint.json"
    gate = lab.root / "reject-endpoint"
    command = [str(lab.args.kernel), "control", "update", "worker0", "--spec", str(spec), "--pipe", lab.pipe]
    with (lab.root / "endpoint-update.json").open("wb") as out, (lab.root / "endpoint-update.err").open("wb") as err:
        client = subprocess.Popen(command, cwd=lab.root, env=lab.env, stdout=out, stderr=err,
                                  **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
        try:
            until = time.monotonic() + 5
            while not marker.exists() and client.poll() is None and time.monotonic() < until:
                time.sleep(.02)
            assert marker.is_file() and client.poll() is None
            target = json.loads(marker.read_bytes())
            pid, port = target["pid"], target["port"]
            assert has_running_pid(pid) and not gate.exists()
            occupied = bind(port)
            assert occupied in ({10013, 10048} if os.name == "nt" else {errno.EADDRINUSE}), occupied
            lab.save(lab.root / "endpoint-before.json", {"pid": pid, "port": port, "live": True,
                                                         "bind_error": occupied, "gate_open": False})
            gate.touch(exist_ok=False)
            assert client.wait(timeout=8) != 0
        finally:
            if client.poll() is None:
                gate.touch(exist_ok=True)
                client.kill()
                client.wait(timeout=5)
    rejected = json.loads((lab.root / "endpoint-update.json").read_bytes())
    assert rejected["error"] == "update_failed" and f"pid={pid}," in rejected["message"], rejected
    assert "test endpoint candidate refused startup" in rejected["message"], rejected
    until = time.monotonic() + 5
    while has_running_pid(pid) and time.monotonic() < until:
        time.sleep(.02)
    gone = not has_running_pid(pid)
    rebound = bind(port)
    assert gone and rebound == 0, (pid, gone, port, rebound)
    assert active() == old
    after = require(lab.echo("after-endpoint-reject"), "completed")
    ids = [r["message_id"] for r in (before, after)]
    assert [r["data"]["generation"] for r in (before, after)] == ["old", "old"]
    assert [(r["message_id"], r["generation"]) for r in executions(lab.root)] == [(i, "old") for i in ids]
    for mid in ids:
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [("worker0.echo", "completed")]
    result = {"pid": pid, "port": port, "process_gone": gone, "rebind_errno": rebound,
              "old_instance": old, "receipts": ids}
    lab.save(lab.root / "endpoint-after.json", result)
    return result