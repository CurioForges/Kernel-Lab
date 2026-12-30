"""Independent ledger and outbound pipe observations for stopping a Python wait."""
import json
from pathlib import Path
import subprocess
import sys

from oracles.ledger import jsonl
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "sdk_wait_cancel_wire_count", "title": "Cancelling a Python SDK wait sends no retry",
    "families": ["L02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/wait_cancel_wire_probe.py",
                "domains/python/disconnect_probe.py", "oracles/ledger.py",
                "scenarios/cases/source_disconnect.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py"],
}


def run(lab):
    attach(lab, "target", "finish", "stable")
    script = Path(__file__).resolve().parents[2] / "domains/python/wait_cancel_wire_probe.py"
    spec = lab.root / "source.json"
    lab.save(spec, {"domain_id": "source", "command": sys.executable,
                    "working_dir": str(lab.root), "args": [str(script)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("source")
    eventually(lambda: route_count(lab, "source.once") == 1, "source ready")
    wire = lab.root / "sdk-wire-count.jsonl"
    marker = lab.root / "wait-stopped.json"
    args = lab.call_args("source.once", "Once", {})
    proc = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        eventually(lambda: marker.exists() or proc.poll() is not None, "local wait stopped")
        if not marker.exists():
            raise AssertionError(proc.communicate(timeout=2))
        cut = json.loads(marker.read_text(encoding="utf-8"))
        mid = cut["id"]
        before = state(lab.db, mid)
        assert [row[0] for row in before["live"]] == ["started"]
        assert not before["audit"] and len(before["outbox"]) == 1
        assert [x["status"] for x in cut["receipts"]] == ["sent", "received", "started"]
        assert cut["local"] == "cancelled" and {x["id"] for x in cut["receipts"]} == {mid}
        successful_writes = jsonl(wire)
        assert len(successful_writes) == 1 and successful_writes[0]["seq"] > 0
        lab.save(lab.root / "pre-release.json", {"id": mid, "started": True,
                 "terminal_count": len(before["audit"]), "writes": successful_writes})
        (lab.root / "release-worker").touch(exist_ok=False)
        out, err = proc.communicate(timeout=10)
        assert proc.returncode == 0, (out, err)
        wrapper = json.loads(out)
        result = require((proc.returncode, wrapper), "completed")["data"]
        assert result["id"] == mid and result["wait"] == "cancelled"
        assert [x["status"] for x in result["receipts"]] == ["sent", "received", "started", "completed"]
        assert {x["id"] for x in result["receipts"]} == {mid}
        after = state(lab.db, mid)
        assert not after["live"] and not after["outbox"]
        row, = after["audit"]
        assert row[0] == "completed" and json.loads(row[1]) == result["receipts"][-1]["data"] == {"effect": "done"}
        assert jsonl(lab.root / "target-stable-entered.jsonl") == jsonl(
            lab.root / "target-stable-effect.jsonl") == [{"message_id": mid}]
        assert jsonl(wire) == successful_writes
        lab.save(lab.root / "outer-receipt.json", wrapper)
        return {"physical_send_writes": 1, "wait": "cancelled", "terminal": "completed", "message_id": mid}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=5)

