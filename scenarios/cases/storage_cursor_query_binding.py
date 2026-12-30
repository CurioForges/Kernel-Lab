"""A storage continuation belongs to the original filters and order."""
from oracles.ledger import query
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_cursor_query_binding",
    "title": "Unchanged cursor rejects changed filter and sort",
    "families": ["F09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}
ROLE = "cursorbinding"


def run(lab):
    attach_storage(lab, ROLE)
    seeds = {"a": (10, True), "b": (20, False), "c": (30, True), "d": (40, False)}
    for ident, (rank, keep) in seeds.items():
        rec, = call(lab, ROLE, op("StorageInsert", {"record_id": ident, "category": "proof"},
                                {"rank": rank, "keep": keep}))
        assert success(rec)["inserted"] is True
    sql = "SELECT * FROM store_cursorbinding ORDER BY record_id"
    before = query(lab.db, sql)
    base = {"page": True, "category": "proof", "limit": 1, "cursor": None,
            "filter": {"keep": True},
            "order_by": {"column": "data", "key": "rank", "type": "integer", "direction": "asc"}}

    def page(params):
        rec, = call(lab, ROLE, op("StorageQuery", params))
        return rec

    cursor = check_page(success(page(base)), ["a"], True)
    original = dict(base, cursor=cursor)
    variants = [
        ("filter", {"filter": {"keep": False}}, "b"),
        ("sort", {"order_by": dict(base["order_by"], direction="desc")}, "c"),
    ]
    evidence = []
    for name, changed, fresh_id in variants:
        fresh = page(dict(base, **changed))
        check_page(success(fresh), [fresh_id], True)
        rejected = page(dict(original, **changed))
        assert rejected["status"] == "contract_invalid", rejected
        assert rejected["data"]["error"] == "invalid_storage_query", rejected
        assert "items" not in rejected["data"] and "next_cursor" not in rejected["data"], rejected
        control = page(original)
        check_page(success(control), ["c"], False)
        assert query(lab.db, sql) == before
        evidence.append({"changed": name, "fresh": fresh["message_id"],
                         "rejected": rejected["message_id"], "original": control["message_id"]})
    lab.save(lab.root / "cursor-binding-trace.json", evidence)
    return {"checked_changes": [x[0] for x in variants], "preserved_rows": len(before)}
