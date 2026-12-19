"""Verify authority and namespace using public SDK storage calls."""
import json

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_owner_crud_cross_read",
    "title": "Owner CRUD visible to authorized readers without changing reader storage",
    "families": ["F02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "scenarios/storage_fixture.py"],
}
OWNER, READER, ID = "sourceproof", "readerproof", "same"


def run(lab):
    for role in (OWNER, READER):
        attach_storage(lab, role)

    def request(role, name, params, data=None):
        receipt, = call(lab, role, op(name, params, data))
        return success(receipt)

    def physical(role):
        assert role in (OWNER, READER)
        return query(lab.db, f"SELECT * FROM store_{role} ORDER BY record_id")

    def visible(domain=None):
        params = {"record_id": ID}
        if domain:
            params["domain"] = domain
        answer = request(READER, "StorageQuery", params)
        assert answer["count"] == len(answer["items"])
        return [(row["record_id"], row["data"]) for row in answer["items"]]

    control = {"owner": "reader", "rank": -1}
    initial = {"owner": "source", "rank": 1}
    updated = {"owner": "source", "rank": 7}
    assert request(READER, "StorageInsert", {"record_id": ID, "category": "proof"}, control)["inserted"]
    baseline = physical(READER)
    assert len(baseline) == 1 and visible() == [(ID, control)]
    assert visible(OWNER) == []
    assert request(OWNER, "StorageInsert", {"record_id": ID, "category": "proof"}, initial)["inserted"]

    def verify(expected):
        payloads = [] if expected is None else [(ID, expected)]
        assert visible(OWNER) == payloads
        got = query(lab.db, "SELECT record_id,data FROM store_sourceproof ORDER BY record_id")
        assert [(k, json.loads(v)) for k, v in got] == payloads
        assert visible() == [(ID, control)]
        assert physical(READER) == baseline

    verify(initial)
    assert request(OWNER, "StorageUpdate", {"record_id": ID, "patch": True}, {"rank": 7})["data"] == updated
    verify(updated)
    request(OWNER, "StorageDelete", {"record_id": ID})
    verify(None)
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"owner_crud": True, "cross_reads": 4, "unchanged_reader_namespace": True}
