"""Prove separate storage operation boundaries with two isolated owner domains."""
import json

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_operation_scope_and_namespace",
    "title": "Owner namespace and individual storage operation boundaries",
    "families": ["F03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "scenarios/storage_fixture.py"],
}


def run(lab):
    a, b = "ownscopea", "ownscopeb"
    for role in (a, b):
        attach_storage(lab, role)

    def insert(key, data):
        return op("StorageInsert", {"record_id": key, "category": "proof"}, data)

    def view(role):
        assert role in {a, b}
        return {r[0]: r[1:] for r in query(lab.db, f"SELECT * FROM store_{role} ORDER BY record_id")}

    def public(role, key):
        r, = call(lab, role, op("StorageQuery", {"category": "proof", "record_id": key}))
        data = success(r)
        assert data["count"] == len(data["items"]) == 1
        assert data["items"][0]["record_id"] == key
        return data["items"][0]["data"]

    assert success(call(lab, a, insert("shared", {"owner": "a", "n": 1}))[0])["inserted"] is True
    assert success(call(lab, a, insert("sibling", {"owner": "a", "n": 2}))[0])["inserted"] is True
    assert success(call(lab, b, insert("shared", {"owner": "b", "n": 3}))[0])["inserted"] is True
    before_a, before_b = view(a), view(b)
    assert set(before_a) == {"shared", "sibling"} and set(before_b) == {"shared"}
    assert public(a, "shared") == {"owner": "a", "n": 1}
    assert public(b, "shared") == {"owner": "b", "n": 3}

    # The probe issues two normal SDK requests, not a transactional API.
    cut = op("StorageUpdate", {"record_id": "shared", "patch": True}, {"n": 10})
    first, refused = call(lab, a, cut, insert("sibling", {"must_not_write": True}))
    assert success(first)["data"] == {"owner": "a", "n": 10}
    assert refused["status"] == "execution_failed" and refused["data"]["error"] == "storage_execution_failed"
    after = view(a)
    assert set(after) == set(before_a) and after["shared"] != before_a["shared"]
    assert after["sibling"] == before_a["sibling"] and view(b) == before_b

    # Reversing the order shows that a rejected operation also does not poison the next.
    refused_first, later = call(lab, a, insert("sibling", {"must_not_write": True}),
                               op("StorageUpdate", {"record_id": "shared", "patch": True}, {"n": 11}))
    assert refused_first["status"] == "execution_failed"
    assert refused_first["data"]["error"] == "storage_execution_failed"
    assert success(later)["data"] == {"owner": "a", "n": 11}
    assert len({r["message_id"] for r in (first, refused, refused_first, later)}) == 4
    final_a = view(a)
    assert set(final_a) == set(before_a)
    assert final_a["sibling"] == before_a["sibling"] and view(b) == before_b
    for role, key, want in ((a, "shared", {"owner": "a", "n": 11}),
                            (a, "sibling", {"owner": "a", "n": 2}),
                            (b, "shared", {"owner": "b", "n": 3})):
        assert public(role, key) == want
        raw, = query(lab.db, f"SELECT data FROM store_{role} WHERE record_id=?", (key,))
        assert json.loads(raw[0]) == want
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"owners": 2, "records": 3, "ordered_operations": [["completed", "execution_failed"],
            ["execution_failed", "completed"]], "unchanged_other_owner_and_sibling": True,
            "own_record_intermediate": 10, "own_record_final": 11, "distinct_request_ids": 4}
