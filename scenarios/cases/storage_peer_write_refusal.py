"""Verify the documented owner-only storage write contract on disposable data."""
import json

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_peer_write_refusal",
    "title": "Documented peer write refusal preserves complete owner and peer rows",
    "families": ["F02"], "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "scenarios/storage_fixture.py"],
}

OWNER, PEER = "ownerdemo", "peerdemo"

def run(lab):
    for role in (OWNER, PEER):
        attach_storage(lab, role)
        r, = call(lab, role, op("StorageInsert", {"record_id": "sample", "category": "demo"},
                               {"name": role}))
        assert success(r)["inserted"]

    def state():
        return {role: query(lab.db, "SELECT * FROM store_" + role + " ORDER BY record_id")
                for role in (OWNER, PEER)}

    def read(role, owner):
        r, = call(lab, role, op("StorageQuery", {"domain": owner, "record_id": "sample"}))
        data = success(r)
        assert data["count"] == len(data["items"]) == 1
        assert data["items"][0]["record_id"] == "sample"
        assert data["items"][0]["data"] == {"name": owner}
        return r

    initial = state()
    for role, rows in initial.items():
        assert len(rows) == 1
        cols = [r[1] for r in query(lab.db, "PRAGMA table_info(store_" + role + ")")]
        assert {"record_id", "data", "created_at", "updated_at"} <= set(cols)
        assert len(rows[0]) == len(cols)
    before_owner = read(OWNER, OWNER)
    before_peer = read(PEER, OWNER)
    cases = [
        op("StorageInsert", {"domain": OWNER, "record_id": "other", "category": "demo"}, {"name": "example"}),
        op("StorageUpdate", {"domain": OWNER, "record_id": "sample", "patch": True}, {"name": "example"}),
        op("StorageDelete", {"domain": OWNER, "record_id": "sample"}),
    ]
    observations = []
    for request in cases:
        r, = call(lab, PEER, request)
        assert r["status"] == "execution_failed" and r["data"]["error"] == "storage_execution_failed"
        assert "cross-domain write forbidden" in r["data"]["reason"], r
        assert OWNER in r["data"]["reason"] and PEER in r["data"]["reason"]
        after = state()
        assert after == initial, (request, initial, after)
        owner = read(OWNER, OWNER)
        peer = read(PEER, PEER)
        assert state() == initial
        observations.append({"request": request, "receipt": r, "rows": after,
                             "owner_read": owner, "peer_read": peer})
    ids = [x["receipt"]["message_id"] for x in observations]
    assert len(set(ids)) == 3
    lab.save(lab.root / "write-refusal-witness.json", {"initial": initial,
        "before_owner": before_owner, "before_peer": before_peer, "observations": observations})
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and not final["duplicate_terminal"]
    assert final["live"] == final["outbox"] == 0
    return {"refused_operations": 3, "unchanged_complete_rows": 2, "ledger": final}
