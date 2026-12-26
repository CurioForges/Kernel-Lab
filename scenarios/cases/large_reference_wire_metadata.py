"""Measure actual normal send and deliver byte units of one declared large C4 reference."""
import hashlib
import json
import subprocess
import shutil
import sys
from pathlib import Path
from oracles.ledger import query, snapshot
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.recovery_fixture import state
from scenarios.cases.object_python_bounded_stream import expected as expected_stream

CASE = {"id": "large_reference_wire_metadata", "title": "Actual large C4 transport unit carries only reference metadata",
        "families": ["G08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/large_reference_wire_probe.py", "oracles/ledger.py",
                    "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/recovery_fixture.py",
                    "scenarios/cases/object_python_bounded_stream.py"]}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/large_reference_wire_probe.py"
    assert shutil.disk_usage(lab.root).free >= 2 * 1024 ** 3, "2 GiB fixture disk headroom required"
    prepared = []
    expected = {}
    size = 256 * 1024 * 1024
    source_digest = expected_stream(size)
    local = b"unrelated-local-control"
    for role, n, digest in (("largesender", size, source_digest), ("largereceiver", len(local), hashlib.sha256(local).hexdigest())):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".prepare", "--json")[1]
                 .get("data", {}).get("count"), role + " Ready")
        r = require(lab.call(role + ".prepare", "Prepare", {}), "completed")
        meta = {"owner": role, "path": "large.bin", "size": n}
        assert r["data"] == meta
        prepared.append(r)
        expected[role] = {**meta, "sha256": digest}
    want = {"remote": expected["largesender"], "own": expected["largereceiver"]}
    raw = lab.root / "large-outer.json"
    gate = lab.root / "large-release"
    with raw.open("wb") as out, (lab.root / "large-stderr.txt").open("wb") as err:
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args("largesender.transfer", "Transfer", {})],
                             cwd=lab.root, env=lab.env, stdout=out, stderr=err)
        try:
            marker = lab.root / "large-receiver.json"
            wait_for(marker.is_file, "actual receiver read", seconds=20)
            trace = json.loads(marker.read_bytes())
            assert trace["result"] == want
            mid = trace["message_id"]
            pending = state(lab.db, mid)
            assert [r[0] for r in pending["live"]] == ["started"] and not pending["audit"]
            [(ident, persisted_frame, priority)] = pending["outbox"]
            frame = json.loads(persisted_frame)
            assert frame["message_id"] == mid and frame["frame_type"] == "deliver"
            assert frame["data"] == {"file": {"__atelier_file__": {"owner": "largesender", "virtual_path": "large.bin"}}}
            send_raw = (lab.root / "wire-send.bin").read_bytes()
            deliver_raw = (lab.root / "wire-deliver.bin").read_bytes()
            assert send_raw.endswith(b"\n") and deliver_raw.endswith(b"\n")
            sent, delivered = json.loads(send_raw), json.loads(deliver_raw)
            assert sent["frame_type"] == "send" and sent["targets"] == ["largereceiver.receive"]
            assert sent["data"] == delivered["data"] == frame["data"]
            assert delivered == frame and delivered["message_id"] == mid
            # Reference envelopes must remain comparable in size to the small
            # object measurement; not a throughput or disk-load test.
            assert 0 < len(send_raw) < 1024 and 0 < len(deliver_raw) < 1024
            assert p.poll() is None and not gate.exists()
            gate.touch(exist_ok=False)
            assert p.wait(timeout=15) == 0
        finally:
            if not gate.exists():
                gate.touch()
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
    outer = json.loads(raw.read_bytes())
    assert outer["status"] == "completed"
    sender = json.loads((lab.root / "large-sender.json").read_bytes())
    assert outer["data"] == sender and sender["outer_id"] == outer["message_id"]
    inner = sender["result"]
    assert (inner["message_id"], inner["target"], inner["status"], inner["policy"], inner["data"]) == (
        mid, "largereceiver.receive", "completed", "durable", want)
    objects = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects ORDER BY owner")
    assert [x[0] for x in objects] == ["largereceiver", "largesender"] and objects[0][3] != objects[1][3]
    for owner, path, size, ident, physical in objects:
        file = Path(physical).resolve()
        assert file == (lab.root / "objects" / owner / ident).resolve()
        assert path == "large.bin" and size == file.stat().st_size == expected[owner]["size"]
        with file.open("rb") as inp:
            assert hashlib.file_digest(inp, "sha256").hexdigest() == expected[owner]["sha256"]
    audits = query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    allr = [*prepared, inner, outer]
    assert [(a,b,c,json.loads(d)) for a,b,c,d in audits] == [(r["message_id"],r["target"],r["status"],r["data"]) for r in allr]
    assert len({r["message_id"] for r in allr}) == 4
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0 and not snap["duplicate_terminal"]
    lab.save(lab.root / "large-digest-witness.json", {"prepared": prepared, "receiver": trace, "sender": sender,
             "outer": outer, "pending": pending, "objects": objects, "audit": audits})
    return {"receiver_bytes": size, "receiver_chunk_bytes": 262144, "local_control_bytes": len(b"unrelated-local-control"),
            "receiver_digest": True, "persisted_reference_only": True, "wire_size_measured": True,
            "send_bytes": len(send_raw), "deliver_bytes": len(deliver_raw)}
