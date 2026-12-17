"""The same public filter and frozen rows across four physical index states."""
import sqlite3
from contextlib import closing

from oracles.ledger import query, snapshot
from oracles.storage import check_ids
from scenarios.cases.storage_index_rebuild_consistency import (
    DATA_INDEX, FIELD, PARAM_INDEX, ROLE, TABLE, state, write,
)
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_filter_fixed_index_states", "title": "Fixed filters across physical index states",
    "families": ["F04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py", "scenarios/cases/storage_index_rebuild_consistency.py"],
}


def run(lab):
    attach_storage(lab, ROLE)
    data = {"data": {FIELD: "match"}, "params": {}, "both": {FIELD: "match"},
            "other": {FIELD: "different"}, "missing": {}}
    for key, item in data.items():
        write(lab, key, item, **({FIELD: "match"} if key in {"params", "both"} else {}))

    def rows():
        return query(lab.db, f"SELECT * FROM {TABLE} ORDER BY created_at,record_id")

    frozen = rows()
    order = [key for key, in query(lab.db, f"SELECT record_id FROM {TABLE} ORDER BY created_at,record_id")]
    assert len(frozen) == len(data) and set(order) == set(data)
    controls = {"match": {"data", "params", "both"}, "different": {"other"}, "absent": set()}
    states = {}
    ids = set()

    def verify(label, indexes):
        assert rows() == frozen
        assert state(lab) == ({"data", "params"}, indexes)
        results = {}
        for value, expected in controls.items():
            ordered = [key for key in order if key in expected]
            for limit in (1, 10):
                receipt, = call(lab, ROLE, op("StorageQuery", {"category": "proof",
                                    "filter": {FIELD: value}, "limit": limit}))
                assert receipt["message_id"] not in ids
                ids.add(receipt["message_id"])
                r = success(receipt)
                check_ids(r, ordered[:limit])
                assert all(item["data"] == data[item["record_id"]] for item in r["items"])
                results[f"{value}:{limit}"] = r["count"]
        assert rows() == frozen and state(lab) == ({"data", "params"}, indexes)
        states[label] = {"indexes": len(indexes), "results": results}

    def restart():
        lab.start()
        attach_storage(lab, ROLE)

    verify("absent", set())
    lab.close()
    config = lab.root / "offline-index.json"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": []})
    rc, reply = lab.cli("--config", str(config), "--rebuild-storage-indexes")
    assert rc == 0, reply
    restart()
    verify("built", {DATA_INDEX, PARAM_INDEX})
    for name, phase, remaining in ((DATA_INDEX, "known_one_column_only", {PARAM_INDEX}),
                                    (PARAM_INDEX, "removed", set())):
        lab.close()
        assert lab.p.poll() is not None
        with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
            conn.execute(f"DROP INDEX {name}")
        restart()
        verify(phase, remaining)
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"states": states, "rows_unchanged": len(frozen), "unique_queries": len(ids)}
