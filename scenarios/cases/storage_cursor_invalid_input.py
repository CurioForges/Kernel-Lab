"""Ordinary pagination input validation: accidental non-cursor string."""
from oracles.ledger import query
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {"id": "storage_cursor_invalid_input", "title": "Non-cursor input rejected, normal continuation preserved",
        "families": ["F09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                    "oracles/storage.py", "scenarios/storage_fixture.py"]}
ROLE = "cursorinput"


def run(lab):
    attach_storage(lab, ROLE)
    for ident, rank in [("a", 10), ("b", 20), ("c", 30)]:
        rec, = call(lab, ROLE, op("StorageInsert", {"record_id": ident, "category": "proof"}, {"rank": rank}))
        assert success(rec)["inserted"] is True
    sql = "SELECT * FROM store_cursorinput ORDER BY record_id"
    before = query(lab.db, sql)
    base = {"page": True, "category": "proof", "limit": 1, "cursor": None,
            "order_by": {"column": "data", "key": "rank", "type": "integer", "direction": "asc"}}
    def page(cursor):
        return call(lab, ROLE, op("StorageQuery", dict(base, cursor=cursor)))[0]
    first = page(None)
    cursor = check_page(success(first), ["a"], True)
    # Ordinary caller mistake: a literal label instead of a continuation.
    # Do not decode, alter, forge or derive a cursor from its internals.
    bad = page("not-a-cursor")
    assert bad["status"] == "contract_invalid" and bad["data"]["error"] == "invalid_storage_query", bad
    assert "items" not in bad["data"] and "next_cursor" not in bad["data"]
    assert query(lab.db, sql) == before
    second = page(cursor)
    next_cursor = check_page(success(second), ["b"], True)
    third = page(next_cursor)
    check_page(success(third), ["c"], False)
    after = query(lab.db, sql)
    assert before == after
    proof = {"first": first, "rejected": bad, "second": second, "third": third,
             "before": before, "after": after, "preserved_rows": len(after)}
    lab.save(lab.root / "ordinary-cursor-input-proof.json", proof)
    return {"valid_pages": 3, "rejected": bad["status"], "error": bad["data"]["error"], "preserved_rows": len(after)}
