"""Verify repeated absent owner-local deletion without a cross-owner side effect."""
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_owner_repeat_delete",
    "title": "Repeated owner-local delete stays absent and preserves the same name in a peer",
    "families": ["G01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_owner_delete_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    primary, peer = "objectprimary", "objectpeer"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_owner_delete_probe.py"
    name = "shared.bin"

    def call(role, op):
        return require(lab.call(role + ".exercise", "OwnerObject", {"op": op}), "completed")

    def objects():
        return query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects ORDER BY owner")

    def present(role):
        return {"names": [name], "owner": role, "path": name, "content": role}

    absent = {"names": [], "status": "execution_failed", "error": "object_not_found"}
    for role in (primary, peer):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, result = lab.ctl("attach", "--spec", str(spec))
        if rc:
            raise RuntimeError(f"object fixture could not attach: {result}")
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".exercise", "--json")[1].get("data", {}).get("count") == 1,
                 "object delete handler registered")
        assert call(role, "put")["data"] == {"written": True}
        assert call(role, "read")["data"] == present(role)
    rows = {row[0]: row for row in objects()}
    assert set(rows) == {primary, peer}
    paths = {}
    for role, row in rows.items():
        assert row[:3] == (role, name, len(role))
        path = Path(row[4]).resolve()
        assert path.parent == (lab.root / "objects" / role).resolve() and path.name == row[3]
        assert path.read_bytes() == role.encode("ascii")
        paths[role] = path

    trace = []
    for deleted in (True, False):
        receipt = call(primary, "delete")
        assert receipt["data"]["deleted"] is deleted, receipt
        assert call(primary, "read")["data"] == absent
        assert call(peer, "read")["data"] == present(peer)
        assert objects() == [rows[peer]]
        assert not paths[primary].exists()
        assert paths[peer].read_bytes() == peer.encode("ascii")
        trace.append({"message_id": receipt["message_id"], "deleted": deleted})
    assert len({r["message_id"] for r in trace}) == 2
    return {"delete_receipts": trace, "peer_index_identity_and_bytes_unchanged": True,
            "deleted_owner_public_and_physical_absence": True}
