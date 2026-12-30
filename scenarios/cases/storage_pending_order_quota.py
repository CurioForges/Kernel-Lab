"""Bound undiscovered page-order requests without dropping valid query results."""
import json

from oracles.ledger import query
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_pending_order_quota",
    "title": "Undiscovered page orders use 64 slots and release one on promotion",
    "families": ["F12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}


def run(lab):
    role = "queueorders"
    attach_storage(lab, role)
    config = lab.root / "pending-order-maintenance.json"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": []})

    def insert(ident, data):
        return op("StorageInsert", {"record_id": ident, "category": "proof"}, data)

    def page(key):
        return op("StorageQuery", {"page": True, "category": "proof", "limit": 5,
                                  "order_by": {"column": "data", "key": key, "type": "integer"}})

    def registry(namespace):
        keys = {raw for raw, in query(lab.db, "SELECT field_key FROM kernel_storage_index_fields "
                                             "WHERE table_name=? AND field_column='page_order'", (namespace,))}
        with (lab.root / "pending-order-registry.jsonl").open("a", encoding="utf-8") as trace:
            trace.write(json.dumps({"namespace": namespace, "keys": sorted(keys)}) + "\n")
        return keys

    table = "store_queueorders"
    pending = table + ":pending_order"
    success(call(lab, role, insert("control", {"known": 1}))[0])
    assert registry(pending) == set()
    for receipt in call(lab, role, *(page(f"pending{i:02}") for i in range(63))):
        check_page(success(receipt), [], False)
    at63 = registry(pending)
    assert len(at63) == 63
    check_page(success(call(lab, role, page("pending63"))[0]), [], False)
    at64 = registry(pending)
    assert len(at64) == 64 and at63 < at64
    for receipt in call(lab, role, page("pending63"), page("overflow"), page("new-after-maintenance")):
        check_page(success(receipt), [], False)
    assert registry(pending) == at64
    assert not registry(table)

    success(call(lab, role, insert("first", {"pending00": 10, "overflow": 20}))[0])
    # Writing a newly discovered key already makes it queryable even without
    # a queued order request or an index built by maintenance.
    check_page(success(call(lab, role, page("overflow"))[0]), ["first"], False)
    assert registry(pending) == at64
    lab.close()
    rc, report = lab.cli("--config", str(config), "--rebuild-storage-indexes")
    assert rc == 0, report
    at_end = registry(pending)
    assert len(at_end) == 63 and at_end < at64
    assert at64 - at_end <= registry(table)

    lab.start()
    attach_storage(lab, role)
    check_page(success(call(lab, role, page("pending00"))[0]), ["first"], False)
    check_page(success(call(lab, role, page("new-after-maintenance"))[0]), [], False)
    assert len(registry(pending)) == 64 and at_end < registry(pending)
    return {"pending_counts": [0, 63, 64, 64, 63, 64],
            "overflow_field_queryable_after_discovery": True, "offline_promotion_freed_one_slot": True}
