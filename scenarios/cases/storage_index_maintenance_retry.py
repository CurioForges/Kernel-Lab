"""Check offline index maintenance after a real isolated SQLite write-lock failure."""
import json
import sqlite3
from contextlib import closing

from oracles.ledger import query
from scenarios.cases.storage_index_rebuild_consistency import (
    DATA_INDEX, FIELD, PARAM_INDEX, ROLE, TABLE, state, write,
)
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_index_maintenance_retry",
    "title": "Offline index maintenance retries after SQLite lock release",
    "families": ["F05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "scenarios/storage_fixture.py", "scenarios/cases/storage_index_rebuild_consistency.py"],
}


def physical(db):
    return {
        "rows": query(db, f"SELECT * FROM {TABLE} ORDER BY record_id"),
        "fields": query(db, "SELECT * FROM kernel_storage_index_fields WHERE table_name=? "
                            "ORDER BY field_column,field_key", (TABLE,)),
        "indexes": query(db, "SELECT name,sql FROM sqlite_schema WHERE name IN (?,?) ORDER BY name",
                         (DATA_INDEX, PARAM_INDEX)),
        "integrity": query(db, "PRAGMA integrity_check"),
    }


def run(lab):
    attach_storage(lab, ROLE)
    write(lab, "data", {FIELD: "match"})
    write(lab, "params", {"from": "params"}, **{FIELD: "match"})
    write(lab, "other", {FIELD: "other"})
    assert state(lab) == ({"data", "params"}, set())
    lab.close()
    assert lab.p.poll() is not None
    target = lab.db
    control = lab.root / "clean-control.db"
    with closing(sqlite3.connect(target)) as original, closing(sqlite3.connect(control)) as copy:
        original.backup(copy)
    baseline = physical(target)
    assert baseline == physical(control) and not baseline["indexes"]

    def maintain(db, label):
        config = lab.root / (label + ".json")
        lab.save(config, {"db_path": str(db), "project_root": str(lab.root / (label + "-objects")),
                          "domains": []})
        return lab.cli("--config", str(config), "--rebuild-storage-indexes", timeout=35)

    with closing(sqlite3.connect(target, timeout=0)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        with closing(sqlite3.connect(target, timeout=0)) as second:
            try:
                second.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                assert exc.sqlite_errorcode == sqlite3.SQLITE_BUSY
            else:
                raise AssertionError("fixture did not hold the write lock")
        rc, result = maintain(target, "locked")
        error = " ".join(result.get(k, "") for k in ("stdout", "stderr")).lower()
        assert rc != 0 and ("database is locked" in error or "databasebusy" in error), result
        assert lock.in_transaction and physical(target) == baseline
        lock.rollback()

    assert physical(target) == baseline
    builds = []
    for db, label in ((target, "retry"), (control, "control")):
        rc, result = maintain(db, label)
        assert rc == 0 and "missing indexes" in result.get("stdout", ""), result
        builds.append(result["stdout"])
    assert builds[0] == builds[1]
    finished = physical(target)
    assert finished == physical(control)
    assert {name for name, _ in finished["indexes"]} == {DATA_INDEX, PARAM_INDEX}
    for key in ("fields", "rows", "integrity"):
        assert finished[key] == baseline[key]

    expected = {"match": {"data": {FIELD: "match"}, "params": {"from": "params"}},
                "other": {"other": {FIELD: "other"}}, "missing": {}}
    audits = {}
    for label, db in (("retry", target), ("control", control)):
        lab.db = db
        lab.start()
        attach_storage(lab, ROLE)
        audits[label] = []
        for value, want in expected.items():
            receipt, = call(lab, ROLE, op("StorageQuery", {"category": "proof", "filter": {FIELD: value}}))
            got = success(receipt)
            assert got["count"] == len(got["items"]) == len(want)
            assert {x["record_id"]: x["data"] for x in got["items"]} == want
            audits[label].append(receipt["message_id"])
        lab.close()
        assert physical(db) == finished
    lab.save(lab.root / "index-retry-evidence.json", {
        "failure_phase": "offline maintenance with independently confirmed write lock",
        "baseline": baseline, "finished": finished, "audit_ids": audits,
    })
    return {"locked_rebuild_rejected": True, "retry_matches_clean_control": True, "public_queries": 6}
