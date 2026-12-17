"""Check ordinary same-owner storage mutations against an independent state model."""
import json

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_record_model_mutations",
    "title": "Owner CRUD follows an independent record model and preserves duplicate timestamps",
    "families": ["F01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py", "scenarios/storage_fixture.py"],
}
ROLE = "recordmodel"


def run(lab):
    attach_storage(lab, ROLE)
    model = {}
    steps = []
    used = set()

    def request(kind, params, data=None):
        r, = call(lab, ROLE, op(kind, params, data))
        assert r["message_id"] not in used
        used.add(r["message_id"])
        return r

    def get(key):
        result = success(request("StorageQuery", {"record_id": key, "category": "proof"}))
        items = result["items"]
        assert [(r["record_id"], r["data"]) for r in items] == (
            [(key, model[key])] if key in model else [])
        return items

    def physical():
        return query(lab.db, "SELECT record_id,message_id,category,data,params,created_at,updated_at"
                             " FROM store_recordmodel ORDER BY record_id")

    def verify(label):
        rows = physical()
        assert [(key, json.loads(data)) for key, _, _, data, *_ in rows] == sorted(model.items())
        by_key = {row[0]: row for row in rows}
        for key in ("target", "control", "missing"):
            items = get(key)
            if items:
                assert items[0]["record_id"] == by_key[key][0] and by_key[key][2] == "proof"
        steps.append({"step": label, "rows": len(rows)})
        return by_key

    def insert(key, data, upsert=False):
        return request("StorageInsert", {"record_id": key, "category": "proof", "upsert": upsert}, data)

    assert success(insert("control", {"keep": True}))["inserted"]
    model["control"] = {"keep": True}
    verify("insert_and_missing")
    first = {"value": 1, "retain": "keep"}
    assert success(insert("target", first))["inserted"]
    model["target"] = first
    rows = verify("insert_existing")
    control = rows["control"]
    before = physical()
    duplicate = insert("target", {"must_not_write": True})
    assert duplicate["status"] == "execution_failed" and duplicate["data"]["error"] == "storage_execution_failed"
    assert physical() == before
    verify("duplicate_preserves_every_column")
    upserted = {"value": 2, "retain": "reset"}
    real_upsert = insert("target", upserted, True)
    assert success(real_upsert)["upserted"]
    model["target"] = upserted
    after = verify("upsert_same_id")
    assert after["target"][1] == real_upsert["message_id"] and after["target"][5] == rows["target"][5]
    assert after["control"] == control

    ops = (
        (True, {"new": "separate"}, {"value": 2, "retain": "reset", "new": "separate"}, "patch_nonoverlap"),
        (True, {"value": 3}, {"value": 3, "retain": "reset", "new": "separate"}, "patch_existing_key"),
        (False, {"fresh": True}, {"fresh": True}, "replace_nonoverlap"),
        (False, {"fresh": False}, {"fresh": False}, "replace_existing_key"),
    )
    for patch, payload, expected, label in ops:
        r = success(request("StorageUpdate", {"record_id": "target", "patch": patch}, payload))
        assert r["data"] == expected
        model["target"] = expected
        assert verify(label)["control"] == control

    for key, expected in (("target", 1), ("target", 0)):
        before = physical()
        r = success(request("StorageDelete", {"record_id": key}))
        assert r["deleted_count"] == expected
        if expected:
            del model[key]
        else:
            assert physical() == before
        assert verify("delete_existing" if expected else "delete_absent")["control"] == control
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"steps": steps, "same_create_time_after_upsert": True, "duplicate_preserved_timestamps": True,
            "unrelated_record_unchanged": True, "unique_storage_request_ids": len(used)}
