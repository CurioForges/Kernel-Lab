"""Replay declared, small C4 schedules against independent byte and index checks."""
import hashlib
from pathlib import Path
import random
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "seeded_object_schedule", "title": "Fixed-seed object schedules match an independent file model",
    "families": ["M06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/seeded_object_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
SEEDS = (19, 8059)
OPS = ("put", "put", "put", "delete", "delete", "read", "read", "read", "list", "list")
OWNER = "seedobjects"


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/seeded_object_probe.py"
    spec = lab.root / "seedobjects-spec.json"
    lab.save(spec, {"domain_id": OWNER, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add(OWNER)
    target = OWNER + ".step"
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1]
             .get("data", {}).get("count") == 1, "object route ready")
    root = (lab.root / "objects" / OWNER).resolve()
    staging = lab.root / "objects" / ".staging" / OWNER

    def call(op, name, **extra):
        return require(lab.call(target, "ObjectStep", {"op": op, "name": name, **extra}),
                       "completed")["data"]

    def reconcile(model):
        rows = query(lab.db, "SELECT virtual_path,object_id,physical_path,size FROM objects WHERE owner=?",
                     (OWNER,))
        assert sorted((name, size) for name, _, _, size in rows) == sorted(
            (name, len(payload)) for name, payload in model.items())
        registered = set()
        for name, oid, disk, _ in rows:
            path = Path(disk)
            assert not path.is_symlink() and path.resolve().parent == root and path.name == oid
            assert path.read_bytes() == model[name], name
            registered.add(path.resolve())
        assert len(registered) == len(rows)
        assert (set(root.iterdir()) if root.exists() else set()) == registered
        assert not staging.exists() or not list(staging.iterdir())

    schedules = []
    for seed in SEEDS:
        rng = random.Random(seed)
        order = list(OPS)
        rng.shuffle(order)
        name = f"seed-{seed}.bin"
        schedules.append({"seed": seed, "name": name,
                          "ops": ["read", "put", *order, "delete", "read"]})
    lab.save(lab.root / "object-schedules.json", {"source": "CLI", "target": target,
             "fixture": "domains/python/seeded_object_probe.py", "schedules": schedules})

    sentinel = b"independent-control"
    assert call("put", "control.bin", hex=sentinel.hex()) == {"committed": True}
    model = {"control.bin": sentinel}
    reconcile(model)
    for schedule in schedules:
        name = schedule["name"]
        for ix, op in enumerate(schedule["ops"]):
            if op == "put":
                payload = f"{schedule['seed']}:{ix}".encode() * (ix + 1)
                assert call(op, name, hex=payload.hex()) == {"committed": True}
                model[name] = payload
            elif op == "delete":
                assert call(op, name) == {"deleted": True}
                model.pop(name, None)
            elif op == "read":
                data = model.get(name)
                expected = {"error": "object_not_found", "status": "execution_failed"} if data is None else {
                    "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
                    "owner": OWNER, "name": name}
                assert call(op, name) == expected, (name, ix, expected)
            else:
                assert call(op, name) == {"entries": sorted([key, len(data)] for key, data in model.items())}
            reconcile(model)
    assert model == {"control.bin": sentinel}
    assert query(lab.db, "PRAGMA integrity_check") == [("ok",)]
    return {"schedules": schedules, "operations": sum(len(s["ops"]) for s in schedules),
            "exact_disk_and_index_after_each_step": True, "unchanged_control_objects": 1,
            "staging_empty_after_each_step": True}
