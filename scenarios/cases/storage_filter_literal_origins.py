"""Compare literal storage filters with independently modeled data and params."""
import json

from oracles.ledger import query, snapshot
from oracles.storage import check_ids, matching
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_filter_literal_origins", "title": "Literal JSON keys and cross-column filter matching",
    "families": ["F04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "oracles/storage.py", "scenarios/storage_fixture.py"],
}


def run(lab):
    role = "filtermodel"
    attach_storage(lab, role)
    text = "\u96ea"
    key = "\u5206\u7c7b"
    data_rows = (
        ("z-data", {"region": "north", "kind": "fresh"}, {}),
        ("b-params", {}, {"region": "north", "kind": "fresh"}),
        ("m-both", {"region": "north"}, {"region": "north", "kind": "fresh"}),
        ("j-split", {"region": "north"}, {"kind": "fresh"}),
        ("a-neither", {"region": "south", "kind": "fresh"}, {"region": "west"}),
        ("e-one", {"region": "north", "kind": "old"}, {}),
        ("f-literal", {key: text, "a.b": text, "a[0]": text}, {}),
        ("g-ascii", {key: "plain", "a.b": "plain", "a[0]": "plain"}, {}),
        ("h-nested-only", {"a": {"b": text}}, {}),
        ("i-array-only", {"a": [text]}, {}),
    )
    model = {}
    for record_id, value, extra in data_rows:
        params = {"category": "proof", "record_id": record_id, **extra}
        receipt, = call(lab, role, op("StorageInsert", params, value))
        assert success(receipt)["inserted"] is True
        model[record_id] = (value, params)
    physical = query(lab.db, "SELECT record_id,data,params FROM store_filtermodel"
                             " ORDER BY created_at,record_id")
    assert len(physical) == len(model)
    assert {mid: (json.loads(data), json.loads(params)) for mid, data, params in physical} == model
    ordered = [(mid, *model[mid]) for mid, _, _ in physical]
    many = (
        ("region", {"region": "north"}, {"z-data", "b-params", "m-both", "j-split", "e-one"}),
        ("region_and_kind", {"region": "north", "kind": "fresh"},
         {"z-data", "b-params", "m-both", "j-split"}),
        ("unicode_key_unicode", {key: text}, {"f-literal"}),
        ("unicode_key_ascii", {key: "plain"}, {"g-ascii"}),
        ("dot_unicode", {"a.b": text}, {"f-literal"}),
        ("dot_ascii", {"a.b": "plain"}, {"g-ascii"}),
        ("bracket_unicode", {"a[0]": text}, {"f-literal"}),
        ("bracket_ascii", {"a[0]": "plain"}, {"g-ascii"}),
        ("negative", {"region": "north", "kind": "absent"}, set()),
    )
    evidence = {}
    ids = set()
    for label, filter_, known in many:
        full = matching(ordered, filter_, len(model))
        assert set(full) == known
        for limit in (1, len(model)):
            r, = call(lab, role, op("StorageQuery", {"category": "proof", "filter": filter_, "limit": limit}))
            assert r["message_id"] not in ids
            ids.add(r["message_id"])
            result = success(r)
            check_ids(result, full[:limit])
            assert all(item["data"] == model[item["record_id"]][0] for item in result["items"])
        evidence[label] = len(full)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0
    return {"dataset_rows": len(model), "query_request_ids": len(ids), "matches_at_full_limit": evidence,
            "limit_one_checked_after_filter": True, "sqlite_matches_fixture": True}
