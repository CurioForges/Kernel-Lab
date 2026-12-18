"""Check bounded diagnostic output as one storage registry reaches capacity."""
from oracles.ledger import query, snapshot
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

ROLE = "diagnosticorder"
TABLE = "store_diagnosticorder"
MARKERS = ("is missing ordering index", "Could not register pending StorageQuery ordering index")
CASE = {
    "id": "storage_pending_order_diagnostics",
    "title": "Repeated page-order queries keep pending state and console diagnostics bounded",
    "families": ["F12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}


def run(lab):
    attach_storage(lab, ROLE)
    log = lab.root / "kernel.log"
    seen = set()

    def warnings():
        return [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
                if any(m in line and TABLE in line for m in MARKERS)]

    def registry():
        return {key for key, in query(lab.db, "SELECT field_key FROM kernel_storage_index_fields "
                                       "WHERE table_name=? AND field_column='page_order'",
                                       (TABLE + ":pending_order",))}

    def pages(keys, expected):
        ops = [op("StorageQuery", {"page": True, "category": "proof", "limit": 3,
                                   "order_by": {"column": "data", "key": k, "type": "integer"}})
               for k in keys]
        for key, receipt in zip(keys, call(lab, ROLE, *ops), strict=True):
            assert receipt["message_id"] not in seen
            seen.add(receipt["message_id"])
            check_page(success(receipt), expected.get(key, []), False)

    assert not warnings() and not registry()
    success(call(lab, ROLE, op("StorageInsert", {"record_id": "b", "category": "proof"}, {"rank": 2}),
                 op("StorageInsert", {"record_id": "a", "category": "proof"}, {"rank": 1}))[0])
    expected = {"rank": ["a", "b"]}
    assert query(lab.db, f"SELECT record_id FROM {TABLE} ORDER BY json_extract(data,'$.rank'), record_id") == [("a",), ("b",)]
    pages(["rank"] * 6, expected)
    positive, = warnings()
    assert "is missing ordering index" in positive
    checkpoints = []
    for begin in range(0, 63, 16):
        pages([f"future{i:02}" for i in range(begin, min(begin + 16, 63))], expected)
    assert len(registry()) == 63 and len(warnings()) == 1
    checkpoints.append({"phase": "below_cap", "pending": 63, "targeted_console_lines": 1})
    pages(["future63", "rank"], expected)
    filled = registry()
    assert len(filled) == 64 and len(warnings()) == 1
    checkpoints.append({"phase": "at_cap", "pending": 64, "targeted_console_lines": 1})
    for _ in range(4):
        pages(["future64"] * 8 + ["future63", "rank"], expected)
        assert registry() == filled and warnings() == [positive]
    checkpoints.append({"phase": "repeat_above_cap", "pending": 64, "targeted_console_lines": 1})
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0
    assert len(seen) == 111
    return {"checkpoints": checkpoints, "query_ids": len(seen), "above_cap_repeats": 32,
            "positive_control": "one console warning for known but unindexed order",
            "diagnostic_surface": "kernel stdout/stderr text only"}
