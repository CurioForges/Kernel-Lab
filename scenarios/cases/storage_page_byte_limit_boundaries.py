"""Check the serialized StorageQuery page budget separately from the row limit."""
import json
import sqlite3
from contextlib import closing

from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_page_byte_limit_boundaries",
    "title": "Storage page byte budget preserves whole rows and usable cursors",
    "families": ["F08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}
CAP = 2 * 1024 * 1024
PAYLOAD = 1048000


def run(lab):
    role = "pagebytes"
    attach_storage(lab, role)
    success(call(lab, role, op("StorageInsert", {"category": "seed"}, {"control": True}))[0])
    fixture = [(ident, category, json.dumps({"body": character * size}, separators=(",", ":")))
               for ident, category, character, size in
               [("a", "near", "a", PAYLOAD), ("b", "near", "b", PAYLOAD),
                ("c", "near", "c", PAYLOAD), ("huge", "huge", "z", CAP)]]
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.executemany("INSERT INTO store_pagebytes "
                         "(record_id,message_id,category,message_type,params,data,created_at,updated_at) "
                         "VALUES (?, ?, ?, 'StorageInsert', '{}', ?, 1, 1)",
                         ((ident, "seed-" + ident, category, data) for ident, category, data in fixture))

    def page(category, cursor=None):
        receipt, = call(lab, role, op("StorageQuery", {"page": True, "category": category,
                                                    "limit": 2000, "cursor": cursor}))
        return receipt

    def validate(result, wanted, more):
        cursor = check_page(result, wanted, more)
        for item in result["items"]:
            assert item["data"] == {"body": item["record_id"] * PAYLOAD}
        size = len(json.dumps(result, separators=(",", ":")).encode("utf-8"))
        assert size <= CAP
        return cursor, size

    first_cursor, size = validate(success(page("near")), ["a", "b"], True)
    assert CAP - 4096 < size < CAP, size
    validate(success(page("near", first_cursor)), ["c"], False)
    huge = page("huge")
    assert huge["status"] == "execution_failed" and huge["data"]["error"] == "resource_exhausted", huge
    assert success(page("seed"))["count"] == 1
    return {"page_bytes_including_cursor": size, "limit_bytes": CAP, "page_counts": [2, 1],
            "oversized_single_row_rejected": True, "normal_category_still_available": True}
