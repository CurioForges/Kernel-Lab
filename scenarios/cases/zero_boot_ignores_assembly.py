"""Observe zero-domain pipe boot with and without a nearby assembly file."""
import json
import sys
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.common import require

CASE = {
    "id": "zero_boot_ignores_assembly", "title": "Pipe boot requires explicit business-domain attachment",
    "families": ["J06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    config = lab.root / "kernel_boot.json"
    observed = []
    assert not config.exists() and not list(lab.root.glob("*.json"))

    def snapshot():
        rc, response = lab.ctl("snapshot")
        assert rc == 0 and response["ok"], response
        return response["data"]

    def phase(label):
        pid = lab.p.pid
        before = snapshot()
        assert not before["domains"] and not before["routes"] and lab.p.poll() is None
        for role in ("worker0", "workerfile"):
            reply = require(lab.echo(label + "-" + role, target=role + ".echo"), "target_invalid")
            assert reply["data"]["error"] == "target_not_found_or_inactive"
        rc, attached = lab.attach("worker0", generation=label)
        assert rc == 0 and attached["ok"]
        after = snapshot()
        current, = after["domains"]
        assert current["domain_id"] == "worker0" and current["pid"] == attached["data"]["pid"]
        assert "worker0.echo" in current["routes"] and "workerfile.echo" not in after["routes"]
        answer = require(lab.echo(label), "completed")
        assert answer["data"] == {"id": label, "role": "worker0", "generation": label}
        observed.append({"phase": label, "kernel_pid": pid, "attached_pid": current["pid"],
                         "assembly_present": config.exists(), "echo": answer["message_id"]})

    phase("absent")
    old = lab.p
    lab.close()
    assert old.poll() is not None
    fixture = Path(__file__).resolve().parents[2] / "domains/python/probe.py"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"),
                      "domains": [{"domain_id": "workerfile", "command": sys.executable,
                                   "working_dir": str(lab.root),
                                   "args": [str(fixture), "workerfile", "unused", str(lab.root)],
                                   "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}]})
    original = config.read_bytes()
    lab.start()
    assert lab.p.pid != old.pid
    phase("irrelevant_file")
    assert config.read_bytes() == original
    assert [(e["id"], e["message_id"]) for e in executions(lab.root)] == [
        (e["phase"], e["echo"]) for e in observed]
    for e in observed:
        row, = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (e["echo"],))
        assert row[:2] == ("worker0.echo", "completed")
        assert json.loads(row[2])["generation"] == e["phase"]
    lab.save(lab.root / "boot-modes.json", observed)
    return {"variants": [e["phase"] for e in observed], "explicit_attachments": 2}
