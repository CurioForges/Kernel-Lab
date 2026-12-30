"""Check the StorageQuery row limit independently of its serialized byte limit."""
import json
import sqlite3
from contextlib import closing

from oracles.ledger import query, snapshot
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_page_row_limit_boundaries",
    "title": "Storage pages reject invalid limits and preserve the 2001st row",
    "families": ["F08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}


def run(lab):
    role = "pagelimits"
    attach_storage(lab, role)
    success(call(lab, role, op("StorageInsert", {"record_id": "fixture", "category": "control"}, {"x": 1}))[0])
    wanted = [f"r{i:04d}" for i in range(2001)]

    # Seed the isolated table, not the kernel or any live database. All equal
    # created_at values force record_id to resolve ties and keep rows small.
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.executemany(
            "INSERT INTO store_pagelimits "
            "(record_id,message_id,category,message_type,params,data,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ((ident, "seed-" + ident, "small", "StorageInsert", "{}", "{}", 1, 1) for ident in wanted),
        )
    assert query(lab.db, "SELECT record_id FROM store_pagelimits WHERE category=? ORDER BY record_id",
                 ("small",)) == [(ident,) for ident in wanted]

    def page(limit, cursor=None):
        receipt, = call(lab, role, op("StorageQuery", {"page": True, "category": "small",
                                                  "limit": limit, "cursor": cursor}))
        return receipt

    for bad_limit in (0, 2001):
        refused = page(bad_limit)
        assert refused["status"] == "contract_invalid", refused
        assert refused["data"]["error"] == "invalid_storage_query", refused

    first = success(page(2000))
    cursor = check_page(first, wanted[:2000], True)
    payload_bytes = len(json.dumps(first, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    assert payload_bytes < 1024 * 1024, payload_bytes
    check_page(success(page(1, cursor)), wanted[2000:], False)

    first_one = check_page(success(page(1)), wanted[:1], True)
    check_page(success(page(2000, first_one)), wanted[1:], False)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["outbox"] == ledger["live"] == 0
    return {"row_seed_count": len(wanted), "rejected_limits": [0, 2001],
            "tested_first_page_limits": [1, 2000], "first_2000_page_bytes": payload_bytes}
