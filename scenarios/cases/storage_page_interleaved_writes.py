"""Compare each page to a fresh keyset oracle after isolated intervening writes."""
import json

from oracles.ledger import query, snapshot
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_page_interleaved_writes",
    "title": "Keyset pages reflect committed changes after the cursor",
    "families": ["F10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}


def run(lab):
    role = "pagelive"
    attach_storage(lab, role)
    order = {"column": "data", "key": "rank", "type": "integer", "direction": "asc"}

    def insert(ident, rank, visible=True):
        return op("StorageInsert", {"record_id": ident, "category": "proof"},
                  {"rank": rank, "visible": visible})

    def update(ident, **data):
        return op("StorageUpdate", {"record_id": ident, "patch": True}, data)

    def apply(*ops):
        for receipt in call(lab, role, *ops):
            success(receipt)

    def page(cursor, limit):
        reply, = call(lab, role, op("StorageQuery", {"page": True, "category": "proof", "order_by": order,
                                                  "cursor": cursor, "limit": limit, "filter": {"visible": True}}))
        return success(reply)

    apply(insert("old", 10), insert("edge", 20), insert("deleted", 30),
          insert("moves-back", 35), insert("leaves-filter", 40),
          insert("enters-filter", 45, False), insert("stays", 50))
    first_cursor = check_page(page(None, 2), ["old", "edge"], True)

    apply(insert("behind", 11), insert("ahead", 25),
          op("StorageDelete", {"record_id": "deleted"}), update("moves-back", rank=12),
          update("leaves-filter", visible=False), update("enters-filter", visible=True),
          update("old", rank=60))
    expected_data = {"behind": (11, True), "moves-back": (12, True), "edge": (20, True),
                     "ahead": (25, True), "leaves-filter": (40, False),
                     "enters-filter": (45, True), "stays": (50, True), "old": (60, True)}
    rows = {ident: json.loads(data) for ident, data in
            query(lab.db, "SELECT record_id,data FROM store_pagelive WHERE category='proof'")}
    assert rows == {k: {"rank": n, "visible": v} for k, (n, v) in expected_data.items()}, rows
    visible = sorted((row["rank"], ident) for ident, row in rows.items() if row["visible"])
    expected = [ident for key, ident in visible if (key, ident) > (20, "edge")]
    assert expected == ["ahead", "enters-filter", "stays", "old"]
    second_cursor = check_page(page(first_cursor, 1), expected[:1], True)
    check_page(page(second_cursor, 3), expected[1:], False)
    check_page(page(None, 20), [ident for _, ident in visible], False)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["outbox"] == ledger["live"] == 0
    return {"intervening_writes": 7, "subsequent_page_limits": [1, 3],
            "old_record_moved_forward_and_reappeared": True,
            "fresh_read_contains_records_inserted_behind_cursor": True}
