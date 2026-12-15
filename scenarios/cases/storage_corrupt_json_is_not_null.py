"""Malformed stored JSON is unlike a valid JSON null in an isolated lab DB."""
import sqlite3
from contextlib import closing

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_corrupt_json_is_not_null",
    "title": "Corrupt stored JSON is rejected and explicit recovery remains available",
    "families": ["F11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "scenarios/storage_fixture.py"],
}
ROLE = "jsonhealth"
BAD = '{"truncated":'


def run(lab):
    attach_storage(lab, ROLE)
    config = lab.root / "storage-json-maintenance.json"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": []})

    def insert(ident, data, upsert=False):
        return op("StorageInsert", {"record_id": ident, "category": ident, "upsert": upsert}, data)

    def read(ident):
        return call(lab, ROLE, op("StorageQuery", {"category": ident}))[0]

    def update(ident, patch, data):
        return call(lab, ROLE, op("StorageUpdate", {"record_id": ident, "patch": patch}, data))[0]

    def physical():
        return query(lab.db, "SELECT record_id,message_id,params,data,created_at,updated_at "
                            "FROM store_jsonhealth ORDER BY record_id")

    def rejected(receipt, field):
        assert receipt["status"] == "execution_failed", receipt
        assert receipt["data"]["error"] == "storage_execution_failed", receipt
        reason = receipt["data"]["reason"]
        assert "corrupt JSON" in reason and ("field " + field) in reason, receipt

    def maintenance():
        return lab.cli("--config", str(config), "--rebuild-storage-indexes")

    for r in call(lab, ROLE, insert("control-null", {"seed": 0}), insert("bad-data", {"seed": 1}),
                  insert("bad-params", {"seed": 2})):
        success(r)
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.execute("UPDATE store_jsonhealth SET data=? WHERE record_id='control-null'", ("null",))
        conn.execute("UPDATE store_jsonhealth SET data=? WHERE record_id='bad-data'", (BAD,))
    assert success(read("control-null"))["items"][0]["data"] is None
    assert success(update("control-null", True, {"actual": "patch"}))["data"] == {"actual": "patch"}

    bad_data = physical()
    rejected(read("bad-data"), "data")
    rejected(update("bad-data", True, {"must_not_write": True}), "data")
    assert physical() == bad_data
    lab.close()
    rc, report = maintenance()
    assert rc != 0 and "corrupt JSON" in str(report) and "field data" in str(report), report
    assert physical() == bad_data
    assert not query(lab.db, "SELECT 1 FROM kernel_storage_index_backfilled WHERE table_name='store_jsonhealth'")

    lab.start()
    attach_storage(lab, ROLE)
    assert success(update("bad-data", False, {"repaired": "data"}))["data"] == {"repaired": "data"}
    assert success(read("bad-data"))["items"][0]["data"] == {"repaired": "data"}
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.execute("UPDATE store_jsonhealth SET params=? WHERE record_id='bad-params'", (BAD,))
    bad_params = physical()
    rejected(read("bad-params"), "params")
    lab.close()
    rc, report = maintenance()
    assert rc != 0 and "corrupt JSON" in str(report) and "field params" in str(report), report
    assert physical() == bad_params
    assert not query(lab.db, "SELECT 1 FROM kernel_storage_index_backfilled WHERE table_name='store_jsonhealth'")

    lab.start()
    attach_storage(lab, ROLE)
    assert success(call(lab, ROLE, insert("bad-params", {"repaired": "params"}, upsert=True))[0])["upserted"]
    assert success(read("bad-params"))["items"][0]["data"] == {"repaired": "params"}
    repaired = physical()
    lab.close()
    rc, report = maintenance()
    assert rc == 0, report
    assert physical() == repaired
    assert query(lab.db, "SELECT 1 FROM kernel_storage_index_backfilled WHERE table_name='store_jsonhealth'") == [(1,)]
    assert snapshot(lab.db)["integrity"] == [("ok",)]
    return {"valid_null": True, "bad_data_patch_rejected": True, "bad_params_read_rejected": True,
            "maintenance_rejected_distinct_corrupt_columns": 2, "explicit_replacements_and_retry": True}
