"""Isolated SQLite statement failure after a real SDK storage record update."""
import json
import sqlite3
from contextlib import closing

from oracles.ledger import query, snapshot
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_field_registration_atomicity",
    "title": "Field discovery failure rolls back the storage record",
    "families": ["F06"],
    "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "coverage": "Isolation DB: record and field metadata rollback on field-registration statement failure; same-process recovery",
    "sources": ["controller/lab.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "scenarios/storage_fixture.py"],
}

ROLE = "atomicstore"
IDENT = "record"
BASE = {"baseline": 1}
NEW = {"baseline": 1, "rollback_probe": "kept only on success"}
FIELD = "rollback_probe"
MARKER = "lab_f06_after_record_write"


def sql(db, statement):
    with closing(sqlite3.connect(db, timeout=5)) as conn, conn:
        conn.execute(statement)


def physical(db):
    return query(db, "SELECT message_id,category,params,data,created_at,updated_at "
                     "FROM store_atomicstore WHERE record_id=?", (IDENT,))


def metadata(db):
    return query(db, "SELECT field_key,field_column FROM kernel_storage_index_fields "
                     "WHERE table_name=? ORDER BY field_key,field_column", ("store_atomicstore",))


def public_matches(lab, keys):
    receipt, = call(lab, ROLE, op("StorageQuery", {"category": "proof", "filter": keys}))
    return {item["record_id"]: item["data"] for item in success(receipt)["items"]}


def run(lab):
    attach_storage(lab, ROLE)
    params = {"record_id": IDENT, "category": "proof", "upsert": True}
    success(call(lab, ROLE, op("StorageInsert", params, BASE))[0])
    before_row, before_fields = physical(lab.db), metadata(lab.db)
    assert len(before_row) == 1 and json.loads(before_row[0][3]) == BASE
    assert ("baseline", "data") in before_fields and (FIELD, "data") not in before_fields
    assert public_matches(lab, {"baseline": 1}) == {IDENT: BASE}
    assert public_matches(lab, {FIELD: NEW[FIELD]}) == {}

    # WHEN checks the new row is already visible *inside* this transaction.
    # RAISE(ABORT) fails this SQL statement, not COMMIT or a power-loss boundary.
    sql(lab.db, """CREATE TRIGGER lab_f06_discovery_abort
        BEFORE INSERT ON kernel_storage_index_fields
        WHEN NEW.table_name='store_atomicstore' AND NEW.field_column='data'
        AND NEW.field_key='rollback_probe'
        AND EXISTS (SELECT 1 FROM store_atomicstore WHERE record_id='record'
                    AND json_extract(data,'$.rollback_probe')='kept only on success')
        BEGIN SELECT RAISE(ABORT,'lab_f06_after_record_write'); END""")
    try:
        failed, = call(lab, ROLE, op("StorageInsert", params, NEW))
        assert failed["status"] == "execution_failed" and MARKER in json.dumps(failed["data"]), failed
        assert physical(lab.db) == before_row, physical(lab.db)
        assert metadata(lab.db) == before_fields, metadata(lab.db)
        assert public_matches(lab, {"baseline": 1}) == {IDENT: BASE}
        assert public_matches(lab, {FIELD: NEW[FIELD]}) == {}
    finally:
        sql(lab.db, "DROP TRIGGER lab_f06_discovery_abort")

    retry, = call(lab, ROLE, op("StorageInsert", params, NEW))
    assert success(retry)["upserted"] is True and retry["message_id"] != failed["message_id"]
    after, = physical(lab.db)
    assert after[0] == retry["message_id"] and json.loads(after[3]) == NEW
    assert set(metadata(lab.db)) == {*before_fields, (FIELD, "data")}
    assert public_matches(lab, {FIELD: NEW[FIELD]}) == {IDENT: NEW}
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0
    return {"row_rolled_back": True, "field_registry_rolled_back": True,
            "fault": failed["data"], "same_process_retry": True,
            "public_query_and_independent_sql": True}
