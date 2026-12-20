"""Continue a normal storage query from a complete SQLite backup."""
import sqlite3
from contextlib import closing

from oracles.ledger import query
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_cursor_backup_restore", "title": "Ordinary storage continuation after database backup restore",
    "families": ["F09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}
ROLE = "backupcursor"
DATA = {"c": 40, "b": 10, "a": 10, "d": 50}


def run(lab):
    clone = type(lab)(lab.args, lab.root / "restored", lab.sdk)
    fresh = type(lab)(lab.args, lab.root / "independent", lab.sdk)

    def seed(instance):
        attach_storage(instance, ROLE)
        for ident, rank in DATA.items():
            receipt, = call(instance, ROLE, op("StorageInsert", {"record_id": ident, "category": "proof"},
                                               {"rank": rank}))
            assert success(receipt)["inserted"] is True

    def page(instance, cursor=None):
        receipt, = call(instance, ROLE, op("StorageQuery", {
            "page": True, "category": "proof", "limit": 2, "cursor": cursor,
            "order_by": {"column": "data", "key": "rank", "type": "integer", "direction": "asc"},
        }))
        return receipt

    def contents(instance):
        return query(instance.db, "SELECT record_id,category,data FROM store_backupcursor ORDER BY record_id")

    try:
        seed(lab)
        first = page(lab)
        cursor = check_page(success(first), ["a", "b"], True)
        expected = contents(lab)
        with closing(sqlite3.connect(lab.db.as_uri() + "?mode=ro", uri=True)) as source, \
                closing(sqlite3.connect(clone.db)) as dest:
            source.backup(dest)
            assert dest.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert list(source.iterdump()) == list(dest.iterdump())
        clone.start()
        fresh.start()
        assert len({lab.p.pid, clone.p.pid, fresh.p.pid}) == 3
        attach_storage(clone, ROLE)
        seed(fresh)
        assert contents(lab) == contents(clone) == contents(fresh) == expected
        control = page(lab, cursor)
        restored = page(clone, cursor)
        for receipt in (control, restored):
            check_page(success(receipt), ["c", "d"], False)
        assert success(control) == success(restored)
        unrelated = page(fresh, cursor)
        assert unrelated["status"] == "contract_invalid", unrelated
        assert unrelated["data"]["error"] == "invalid_storage_query", unrelated
        assert "items" not in unrelated["data"] and "next_cursor" not in unrelated["data"]
        own_first = page(fresh)
        own_cursor = check_page(success(own_first), ["a", "b"], True)
        own_second = page(fresh, own_cursor)
        check_page(success(own_second), ["c", "d"], False)
        assert contents(lab) == contents(clone) == contents(fresh) == expected
        lab.save(lab.root / "backup-continuation.json", {
            "pids": [lab.p.pid, clone.p.pid, fresh.p.pid], "rows": expected,
            "queries": {name: receipt["message_id"] for name, receipt in
                        [("first", first), ("source", control), ("restored", restored),
                         ("unrelated", unrelated), ("independent_first", own_first),
                         ("independent_second", own_second)]},
        })
        return {"rows": len(expected), "same_result_after_restore": True,
                "independent_database_unchanged": True}
    finally:
        try:
            fresh.close()
        finally:
            clone.close()
