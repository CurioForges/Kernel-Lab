"""Measure actual normal send and deliver bytes of a small C4 reference."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from oracles.ledger import query, snapshot
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.recovery_fixture import state

CASE = {"id": "small_reference_wire_metadata", "title": "Actual small C4 transport unit carries only reference metadata",
        "families": ["G08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/small_reference_wire_probe.py", "oracles/ledger.py",
                    "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/recovery_fixture.py"]}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/small_reference_wire_probe.py"
    prepared = []
    expected = {}
    for role, data in (("smallsender", bytes(range(256)) * 4), ("smallreceiver", b"unrelated-local-control")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".prepare", "--json")[1]
                 .get("data", {}).get("count"), role + " Ready")
        r = require(lab.call(role + ".prepare", "Prepare", {}), "completed")
        meta = {"owner": role, "path": "small.bin", "size": len(data)}
        assert r["data"] == meta
        prepared.append(r)
        expected[role] = {**meta, "sha256": hashlib.sha256(data).hexdigest()}
    want = {"remote": expected["smallsender"], "own": expected["smallreceiver"]}
    raw = lab.root / "small-outer.json"
    gate = lab.root / "small-release"
    with raw.open("wb") as out, (lab.root / "small-stderr.txt").open("wb") as err:
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args("smallsender.transfer", "Transfer", {})],
                             cwd=lab.root, env=lab.env, stdout=out, stderr=err)
        try:
            marker = lab.root / "small-receiver.json"
            wait_for(marker.is_file, "actual receiver read", seconds=5)
            trace = json.loads(marker.read_bytes())
            assert trace["result"] == want
            mid = trace["message_id"]
            pending = state(lab.db, mid)
            assert [r[0] for r in pending["live"]] == ["started"] and not pending["audit"]
            [(ident, persisted_frame, priority)] = pending["outbox"]
            frame = json.loads(persisted_frame)
            assert frame["message_id"] == mid and frame["frame_type"] == "deliver"
            assert frame["data"] == {"file": {"__atelier_file__": {"owner": "smallsender", "virtual_path": "small.bin"}}}
            send_raw = (lab.root / "wire-send.bin").read_bytes()
            deliver_raw = (lab.root / "wire-deliver.bin").read_bytes()
            assert send_raw.endswith(b"\n") and deliver_raw.endswith(b"\n")
            sent, delivered = json.loads(send_raw), json.loads(deliver_raw)
            assert sent["frame_type"] == "send" and sent["targets"] == ["smallreceiver.receive"]
            assert sent["data"] == delivered["data"] == frame["data"]
            assert delivered == frame and delivered["message_id"] == mid
            assert 0 < len(send_raw) < 1024 and 0 < len(deliver_raw) < 1024
            assert p.poll() is None and not gate.exists()
            gate.touch(exist_ok=False)
            assert p.wait(timeout=6) == 0
        finally:
            if not gate.exists():
                gate.touch()
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
    outer = json.loads(raw.read_bytes())
    assert outer["status"] == "completed"
    sender = json.loads((lab.root / "small-sender.json").read_bytes())
    assert outer["data"] == sender and sender["outer_id"] == outer["message_id"]
    inner = sender["result"]
    assert (inner["message_id"], inner["target"], inner["status"], inner["policy"], inner["data"]) == (
        mid, "smallreceiver.receive", "completed", "durable", want)
    objects = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects ORDER BY owner")
    assert [x[0] for x in objects] == ["smallreceiver", "smallsender"] and objects[0][3] != objects[1][3]
    for owner, path, size, ident, physical in objects:
        file = Path(physical).resolve()
        assert file == (lab.root / "objects" / owner / ident).resolve()
        assert path == "small.bin" and size == file.stat().st_size == expected[owner]["size"]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == expected[owner]["sha256"]
    audits = query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    allr = [*prepared, inner, outer]
    assert [(a,b,c,json.loads(d)) for a,b,c,d in audits] == [(r["message_id"],r["target"],r["status"],r["data"]) for r in allr]
    assert len({r["message_id"] for r in allr}) == 4
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0 and not snap["duplicate_terminal"]
    lab.save(lab.root / "small-digest-witness.json", {"prepared": prepared, "receiver": trace, "sender": sender,
             "outer": outer, "pending": pending, "objects": objects, "audit": audits})
    return {"receiver_bytes": 1024, "local_control_bytes": len(b"unrelated-local-control"),
            "receiver_digest": True, "persisted_reference_only": True, "wire_size_measured": True,
            "send_bytes": len(send_raw), "deliver_bytes": len(deliver_raw)}
