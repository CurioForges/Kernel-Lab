"""Prove old-generation service during a pending update that later fails."""
import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.common import require

CASE = {
    "id": "rolling_pending_rejection",
    "title": "Old generation handles calls while a candidate waits and then fails",
    "families": ["J02"], "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py",
                "domains/python/discovery_client.py"],
}


def run(lab):
    lab.attach("worker0", "old")
    spec = json.loads((lab.root / "worker0-old.json").read_text(encoding="utf-8"))
    path = lab.root / "held-rejection.json"
    spec["args"][2] = "held-reject"
    lab.save(path, spec)

    def instance():
        rc, response = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and response["data"]["count"] == 1, response
        row, = response["data"]["handlers"]
        assert row["status"] == "active", row
        return row["instance_id"]

    observer = lab.root / "observer.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/discovery_client.py"
    lab.save(observer, {"domain_id": "observer", "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), "observer"], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(observer))[0] == 0
    lab.names.add("observer")
    for _ in range(30):
        _, reply = lab.ctl("handlers", "--target", "observer.inspect", "--json")
        if reply.get("data", {}).get("count") == 1:
            break
        time.sleep(.03)
    else:
        raise RuntimeError("SDK discovery fixture not ready")

    def sdk_instance():
        reply = require(lab.cli(*lab.call_args("observer.inspect", "Inspect",
                                              {"view": "full", "scope": "business", "target": "worker0.echo",
                                               "include_inactive": True}), timeout=3), "completed")["data"]
        data = reply["data"]
        assert data["routes"] == ["worker0.echo"] and data["count"] == 1, data
        row, = data["handlers"]
        assert row["status"] == "active", row
        return row["instance_id"]

    seen = []

    def call(label, generation):
        reply = require(lab.cli(*lab.call_args("worker0.echo", "Echo", {"id": label, "mode": "echo"}),
                                timeout=3), "completed")
        assert reply["data"] == {"id": label, "role": "worker0", "generation": generation}, reply
        mid = reply["message_id"]
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            ("worker0.echo", "completed")]
        seen.append((label, generation, mid))
        return mid

    old = instance()
    call("before", "old")
    pid_file = lab.root / "held-candidate.pid"
    gate = lab.root / "reject-candidate"
    with ExitStack() as stack:
        output = stack.enter_context((lab.root / "update-rejected.json").open("wb"))
        err = stack.enter_context((lab.root / "update-rejected.stderr").open("wb"))
        cmd = ["control", "update", "worker0", "--spec", str(path), "--pipe", lab.pipe]
        client = subprocess.Popen([str(lab.args.kernel), *cmd], cwd=lab.root, env=lab.env, stdout=output,
                                  stderr=err, **({"creationflags": subprocess.CREATE_NO_WINDOW}
                                                 if sys.platform == "win32" else {}))

        def terminate():
            if client.poll() is None:
                client.kill()
                client.wait(timeout=5)

        stack.callback(terminate)
        deadline = time.monotonic() + 4
        pid = 0
        while time.monotonic() < deadline and client.poll() is None:
            if pid_file.is_file():
                value = pid_file.read_text(encoding="utf-8")
                if value.isdigit():
                    pid = int(value)
                    break
            time.sleep(.01)
        assert pid > 0 and not gate.exists() and client.poll() is None, "candidate never entered held startup"
        assert sdk_instance() == old
        mids = [call(label, "old") for label in ("held-1", "held-2")]
        assert sdk_instance() == old
        assert not gate.exists() and client.poll() is None
        lab.save(lab.root / "pending-witness.json", {"candidate_pid": pid, "old_instance": old, "messages": mids,
                                                      "update_pending": True, "gate_open": False})
        gate.touch(exist_ok=False)
        rc = client.wait(timeout=8)
    denied = json.loads((lab.root / "update-rejected.json").read_text(encoding="utf-8"))
    assert rc != 0 and denied["error"] == "update_failed", denied
    assert f"pid={pid}," in denied["message"] and "deliberate rejection after startup gate" in denied["message"], denied
    assert instance() == old
    call("after-rejection", "old")

    spec["args"][2] = "replacement"
    path = lab.root / "healthy-startup.json"
    lab.save(path, spec)
    rc, accepted = lab.ctl("update", "worker0", "--spec", str(path))
    assert rc == 0, accepted
    new = instance()
    assert new > old and accepted["data"]["instance_id"] == new
    call("after-correction", "replacement")
    assert [(r["id"], r["generation"], r["message_id"]) for r in executions(lab.root)] == seen
    return {"old_instance": old, "new_instance": new, "pending_calls": mids, "candidate_pid": pid}
