"""Public SDK queries remain correct through offline storage-index maintenance."""
import json
import sqlite3
from contextlib import closing

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_index_rebuild_consistency",
    "title": "Storage queries remain correct with absent, built and rebuilt indexes",
    "families": ["F05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "scenarios/storage_fixture.py"],
}

ROLE = "indexstore"
TABLE = "store_indexstore"
FIELD = "indexed_tag"
DATA_INDEX = f"idx_storage_json_{TABLE.encode().hex()}_data_{FIELD.encode().hex()}"
PARAM_INDEX = f"idx_storage_json_{TABLE.encode().hex()}_params_{FIELD.encode().hex()}"


def state(lab):
    cols = query(lab.db, "SELECT field_column FROM kernel_storage_index_fields "
                        "WHERE table_name=? AND field_key=?", (TABLE, FIELD))
    indexes = query(lab.db, "SELECT name FROM sqlite_schema WHERE type='index' AND tbl_name=? "
                           "AND name IN (?,?)", (TABLE, DATA_INDEX, PARAM_INDEX))
    return {col for col, in cols}, {index for index, in indexes}


def matches(lab, value):
    receipt, = call(lab, ROLE, op("StorageQuery", {"category": "proof", "filter": {FIELD: value}}))
    rows = success(receipt)["items"]
    indexed = {row["record_id"]: row["data"] for row in rows}
    assert len(rows) == len(indexed), rows
    return indexed


def write(lab, ident, data, **additional):
    receipt, = call(lab, ROLE, op("StorageInsert", {"record_id": ident, "category": "proof",
                                                   **additional}, data))
    assert success(receipt)["inserted"] is True


def run(lab):
    attach_storage(lab, ROLE)
    config = lab.root / "offline-index-maintenance.json"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": []})
    phases = {}

    def verify(label, columns, indexes, expected):
        seen_columns, seen_indexes = state(lab)
        assert (seen_columns, seen_indexes) == (set(columns), set(indexes))
        physical = {}
        for key, data, params in query(lab.db, f"SELECT record_id,data,params FROM {TABLE}"):
            physical[key] = {"data": json.loads(data), "params": json.loads(params)}
        by_value = {
            value: {key: row["data"] for key, row in physical.items()
                    if row["data"].get(FIELD) == value or row["params"].get(FIELD) == value}
            for value in ("match", "distractor", "absent")
        }
        assert by_value["match"] == expected
        assert matches(lab, "match") == expected
        assert matches(lab, "distractor") == {"other": {FIELD: "distractor"}}
        assert matches(lab, "absent") == {}
        phases[label] = {
            "columns": sorted(seen_columns), "indexes": sorted(seen_indexes),
            "rows": physical, "query_matches": {value: sorted(rows) for value, rows in by_value.items()},
        }

    def maintain():
        assert lab.p.poll() is not None
        rc, result = lab.cli("--config", str(config), "--rebuild-storage-indexes")
        if rc != 0:
            raise AssertionError(f"offline storage index maintenance failed: {result}")

    def restart():
        lab.start()
        attach_storage(lab, ROLE)

    from_data = {FIELD: "match"}
    from_params = {"source": "params-only"}
    write(lab, "data", from_data)
    write(lab, "other", {FIELD: "distractor"})
    write(lab, "missing", {})
    verify("index_absent", ["data"], [], {"data": from_data})

    lab.close()
    maintain()
    restart()
    verify("data_index_built", ["data"], [DATA_INDEX], {"data": from_data})

    write(lab, "params", from_params, **{FIELD: "match"})
    expected = {"data": from_data, "params": from_params}
    verify("new_params_column_without_index", ["data", "params"], [DATA_INDEX], expected)

    lab.close()
    maintain()
    restart()
    verify("both_indexes_built", ["data", "params"], [DATA_INDEX, PARAM_INDEX], expected)

    lab.close()
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.execute(f"DROP INDEX {DATA_INDEX}")
    restart()
    verify("data_index_dropped", ["data", "params"], [PARAM_INDEX], expected)

    lab.close()
    maintain()
    restart()
    verify("data_index_rebuilt", ["data", "params"], [DATA_INDEX, PARAM_INDEX], expected)

    # Keep all data and index registry rows; remove just the two physical indexes offline.
    lab.close()
    assert lab.p.poll() is not None
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.execute(f"DROP INDEX {DATA_INDEX}")
        conn.execute(f"DROP INDEX {PARAM_INDEX}")
    restart()
    verify("both_indexes_removed", ["data", "params"], [], expected)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["outbox"] == ledger["live"] == 0
    lab.save(lab.root / "index-maintenance-phases.json", phases)
    return {"verified_phases": list(phases), "query_assertions": 3 * len(phases), "expression_indexes": 2}
