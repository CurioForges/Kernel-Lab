"""Correlate a native Python-to-Node C4 reference, its bytes, and its receipt."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "object_python_to_node", "title": "Python VFS handle resolves to original owner and bytes in Node",
    "families": ["G08"], "scope": "partial family sample", "platforms": ["windows", "linux"],
    "sources": ["controller/lab.py", "domains/python/object_to_node_probe.py",
                "domains/nodejs/object_from_python_probe.cjs", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/cases/sdk_pair_routing.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py"],
}
HOOKS = {
    "vfs-hooks.mjs": "879ed7aff029ffde988b58f2cae03d1ecf39d2c6f901e839b96bb73167054109",
    "vfs-loader.mjs": "fd34d1fcbb03f890ef6b2f4323beaba2df3ad816f66510c9ac0a846d3e0727bb",
    "vfs-shim.mjs": "12c2bf8ebd754fa8f43e2f2ae2ac4dee4eb1ad86be6e63f5b180f2ee4368cf06",
}


def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    node = shutil.which("node")
    assert node
    for path, digest in {entry: FROZEN_NODE_SHA, **{entry.with_name(n): h for n, h in HOOKS.items()}}.items():
        assert hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest, path.name
    repo = Path(__file__).resolve().parents[2]
    name = "shared.bin"
    for role, command, args in (
        ("c4sender", sys.executable, [str(repo / "domains/python/object_to_node_probe.py")]),
        ("c4receiver", node, [str(repo / "domains/nodejs/object_from_python_probe.cjs"), str(entry), str(lab.root)]),
    ):
        spec = lab.root / f"{role}.json"
        lab.save(spec, {"domain_id": role, "command": command, "args": args, "working_dir": str(lab.root),
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".prepare", "--json")[1]
                 .get("data", {}).get("count") == 1, role + " Ready")

    sender = bytes(range(256)) * 4096
    control = b"node-local-control"
    expected = {}
    for role, data in (("c4sender", sender), ("c4receiver", control)):
        meta = {"owner": role, "path": name, "size": len(data)}
        assert require(lab.call(role + ".prepare", "Prepare", {}), "completed")["data"] == meta
        expected[role] = {**meta, "sha256": hashlib.sha256(data).hexdigest()}

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(lab.call, "c4sender.transfer", "Transfer", {})
        try:
            path = lab.root / "node-execution.json"
            wait_for(path.is_file, "Node received and read both objects", seconds=8)
            trace = json.loads(path.read_bytes())
            mid = trace["mid"]
            expected_result = {"remote": expected["c4sender"],
                               "own": {k: expected["c4receiver"][k] for k in ("size", "sha256")}}
            assert trace["result"] == expected_result and not future.done(), trace
            pending = state(lab.db, mid)
            assert [row[0] for row in pending["live"]] == ["started"]
            [(_, raw_frame, _)] = pending["outbox"]
            frame = json.loads(raw_frame)
            assert frame["message_id"] == mid and frame["frame_type"] == "deliver"
            wire = frame["data"]
            assert wire == {"files": [{"ref": {"__atelier_file__": {
                "owner": "c4sender", "virtual_path": name}}}]}, wire
            assert len(json.dumps(wire)) < 256
            lab.save(lab.root / "live-reference.json", frame)
        finally:
            (lab.root / "release").touch()
        outer = require(future.result(timeout=20), "completed")
    reply = outer["data"]["result"]
    assert outer["data"]["sent_id"] == reply["message_id"] == mid
    assert reply["status"] == "completed" and reply["data"] == expected_result
    final = state(lab.db, mid)
    assert not final["outbox"] and not final["live"]
    [(status, body)] = final["audit"]
    assert status == "completed" and json.loads(body) == expected_result

    objects = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects ORDER BY owner")
    assert [r[0] for r in objects] == ["c4receiver", "c4sender"]
    assert objects[0][3] != objects[1][3]
    for owner, path, size, ident, physical in objects:
        p = Path(physical).resolve()
        assert p == (lab.root / "objects" / owner / ident).resolve()
        assert path == name and size == expected[owner]["size"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == expected[owner]["sha256"]
    return {"source_sdk": "python", "target_sdk": "node", "message_id": mid,
            "result": expected_result, "reference_only": True, "node_sdk_sha256": FROZEN_NODE_SHA}
