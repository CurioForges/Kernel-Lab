"""Check that storage JSON equality preserves type, shape, and missing-vs-null semantics."""
import json

from oracles.ledger import query, snapshot
from oracles.storage import check_ids, matching
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_filter_typed_equality", "title": "Typed JSON equality in public storage filters",
    "families": ["F04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "oracles/storage.py", "scenarios/storage_fixture.py"],
}


def run(lab):
    role = "typemodel"
    attach_storage(lab, role)
    fixtures = {
        "missing": {}, "null": {"key": None},
        "true": {"key": True}, "false": {"key": False},
        "integer": {"key": 1}, "integer-zero": {"key": 0}, "float": {"key": 1.25},
        "object": {"key": {"a": 1, "z": [2, None]}},
        "array": {"key": [1, 2]}, "array-reversed": {"key": [2, 1]},
        "string": {"key": "1"},
    }
    model = {}
    for key, payload in fixtures.items():
        params = {"record_id": key, "category": "types"}
        r, = call(lab, role, op("StorageInsert", params, payload))
        assert success(r)["inserted"]
        model[key] = (payload, params)
    phys = query(lab.db, "SELECT record_id,data,params FROM store_typemodel ORDER BY created_at,record_id")
    assert [key for key, *_ in phys] and len(phys) == len(model)
    for key, data, params in phys:
        assert json.dumps(json.loads(data), sort_keys=True) == json.dumps(model[key][0], sort_keys=True)
        assert json.loads(params) == model[key][1]
    seq = [(key, *model[key]) for key, *_ in phys]
    cases = (
        ("explicit_null", None, ["null"]),
        ("true_not_one", True, ["true"]),
        ("false_not_zero", False, ["false"]),
        ("one_not_true_or_string", 1, ["integer"]),
        ("zero_not_false", 0, ["integer-zero"]),
        ("float_exact", 1.25, ["float"]),
        ("float_different", 1.5, []),
        ("object_keys_reordered", {"z": [2, None], "a": 1}, ["object"]),
        ("object_value_different", {"z": [2, 0], "a": 1}, []),
        ("array_forward", [1, 2], ["array"]),
        ("array_reversed", [2, 1], ["array-reversed"]),
        ("array_different", [1, 2, 3], []),
        ("string_not_numeric", "1", ["string"]),
    )
    evidence = {}
    used = set()
    for label, payload, wanted in cases:
        expected = matching(seq, {"key": payload}, len(model))
        assert expected == wanted, (label, expected)
        receipt, = call(lab, role, op("StorageQuery", {"category": "types", "filter": {"key": payload},
                                                     "limit": len(model)}))
        assert receipt["message_id"] not in used
        used.add(receipt["message_id"])
        result = success(receipt)
        check_ids(result, expected)
        for item in result["items"]:
            assert json.dumps(item["data"], sort_keys=True) == json.dumps(fixtures[item["record_id"]], sort_keys=True)
        evidence[label] = len(expected)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0
    return {"stored_rows": len(phys), "query_request_ids": len(used), "match_counts": evidence,
            "missing_is_not_explicit_null": True, "sqlite_types_match": True}
