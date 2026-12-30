"""Observe when the configured C4 root is materialized after zero-domain control boot."""
import hashlib
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "empty_boot_c4_activation",
    "title": "First C4 write uses the root provided at zero-domain control boot",
    "families": ["A01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_owner_delete_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    root = lab.root / "objects"
    owner, name = "objectfirst", "shared.bin"
    target = owner + ".exercise"

    def snapshot():
        rc, reply = lab.ctl("snapshot")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]

    def rows():
        return query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects")

    rc, reply = lab.ctl("ping")
    assert rc == 0 and reply["data"]["pong"] is True and lab.p.poll() is None, reply
    boot = snapshot()
    assert not boot["domains"] and not boot["routes"] and not rows()
    at_ping = root.is_dir()

    spec = lab.root / "object-first.json"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_owner_delete_probe.py"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), owner], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, attached = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"object fixture attach failed: {attached}")
    lab.names.add(owner)
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "first object handler registered")
    active, = snapshot()["domains"]
    assert active["pid"] == attached["data"]["pid"] and target in active["routes"]
    assert not rows()
    before_write = root.is_dir()
    write = require(lab.call(target, "OwnerObject", {"op": "put"}), "completed")
    assert write["data"] == {"written": True}
    row, = rows()
    assert tuple(row[:3]) == (owner, name, len(owner)), row
    path = Path(row[4]).resolve(strict=True)
    assert root.resolve().parent == lab.root.resolve()
    assert path == root.resolve() / owner / row[3], row
    physical = path.read_bytes()
    assert physical == owner.encode("ascii")
    read = require(lab.call(target, "OwnerObject", {"op": "read"}), "completed")
    assert read["data"] == {"names": [name], "owner": owner, "path": name, "content": owner}
    assert rows() == [row]
    lab.save(lab.root / "c4-root-observations.json", {
        "root_at_ping": at_ping, "root_before_write": before_write, "root_after_write": root.is_dir(),
        "root_relative_path": root.relative_to(lab.root).as_posix(),
        "object_relative_path": path.relative_to(lab.root.resolve()).as_posix(),
        "object_sha256": hashlib.sha256(physical).hexdigest(),
        "owner": owner, "virtual_path": name, "message_ids": [write["message_id"], read["message_id"]],
    })
    return {"entry": "control_zero_domains", "root_at_ping": at_ping, "root_before_write": before_write,
            "root_after_write": True, "c4_sdk_roundtrip_and_physical_bytes": True}
