"""A deferred constraint at the storage transaction COMMIT must roll back both records and field facts."""
import json
import sqlite3
from contextlib import closing
from oracles.ledger import query
from scenarios.storage_fixture import attach_storage, call, op, success

CASE={"id":"storage_deferred_commit_failure","title":"Storage record and field registry rollback on actual deferred COMMIT failure",
      "families":["F06"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/storage_probe.py","oracles/ledger.py",
                 "scenarios/storage_fixture.py"]}
ROLE="commitstore"
TABLE="store_commitstore"
BASE={"baseline":1}
NEW={"baseline":2,"commit_probe":"after-commit-only"}
PARAMS={"record_id":"subject","category":"proof","upsert":True}
TRIGGER="""CREATE TRIGGER lab_storage_commit_failure AFTER INSERT ON kernel_storage_index_fields
 WHEN NEW.table_name='store_commitstore' AND NEW.field_column='data' AND NEW.field_key='commit_probe'
 AND EXISTS (SELECT 1 FROM store_commitstore WHERE record_id='subject'
 AND json_extract(data,'$.commit_probe')='after-commit-only')
 BEGIN INSERT INTO lab_storage_child VALUES (1); END"""

def run(lab):
    attach_storage(lab,ROLE)
    def ask(kind,params,data=None):
        r,=call(lab,ROLE,op(kind,params,data))
        return r
    def snapshot():
        return {"rows":query(lab.db,f"SELECT * FROM {TABLE} ORDER BY record_id"),
                "fields":query(lab.db,"SELECT * FROM kernel_storage_index_fields WHERE table_name=? ORDER BY field_key,field_column",(TABLE,))}
    def public(expected):
        r=ask("StorageQuery",{"record_id":"subject"})
        items=success(r)["items"]
        assert len(items)==1 and items[0]["data"]==expected
        return r
    seed=ask("StorageInsert",PARAMS,BASE)
    assert success(seed)["inserted"]
    neighbor=ask("StorageInsert",{"record_id":"neighbor","category":"proof"},{"baseline":99})
    assert success(neighbor)["inserted"]
    before=public(BASE)
    old=snapshot()
    assert len(old["rows"])==2 and not any("commit_probe" in row for row in old["fields"])
    with closing(sqlite3.connect(lab.db,isolation_level=None,timeout=5)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""CREATE TABLE lab_storage_parent(id INTEGER PRIMARY KEY);
 CREATE TABLE lab_storage_child(id INTEGER PRIMARY KEY,
 FOREIGN KEY(id) REFERENCES lab_storage_parent(id) DEFERRABLE INITIALLY DEFERRED);""")
        db.execute("BEGIN")
        try:
            db.execute("INSERT INTO lab_storage_child VALUES (1)")
            assert db.execute("SELECT id FROM lab_storage_child").fetchall()==[(1,)]
            try:
                db.execute("COMMIT")
            except sqlite3.IntegrityError as e:
                assert e.sqlite_errorcode==sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY
                calibration={"statement":"succeeded","commit":e.sqlite_errorname}
            else:
                raise AssertionError("fixture did not enforce deferred COMMIT")
        finally:
            if db.in_transaction:db.execute("ROLLBACK")
        assert db.execute("SELECT id FROM lab_storage_child").fetchall()==[]
        db.execute(TRIGGER)
        try:
            failed=ask("StorageInsert",PARAMS,NEW)
            unchanged=snapshot()
            child=db.execute("SELECT id FROM lab_storage_child").fetchall()
            lab.save(lab.root/"failed-commit.json",{"calibration":calibration,"trigger":TRIGGER,"before":old,
                    "after":unchanged,"child":child,"failed":failed})
            assert failed["status"]=="execution_failed" and "FOREIGN KEY constraint failed" in json.dumps(failed["data"]),failed
            assert not child and unchanged==old,(unchanged,old)
            during=public(BASE)
        finally:
            db.executescript("DROP TRIGGER lab_storage_commit_failure; DROP TABLE lab_storage_child; DROP TABLE lab_storage_parent;")
    retry=ask("StorageInsert",PARAMS,NEW)
    assert success(retry)["upserted"] and retry["message_id"]!=failed["message_id"]
    after=public(NEW)
    fresh=snapshot()
    assert fresh["rows"][0]==old["rows"][0] and fresh["rows"][1]!=old["rows"][1]
    assert len(fresh["fields"])==len(old["fields"])+1 and all(row in fresh["fields"] for row in old["fields"])
    assert any("commit_probe" in row for row in fresh["fields"])
    assert query(lab.db,"pragma integrity_check")==[("ok",)]
    lab.save(lab.root/"commit-recovery.json",{"seed":seed,"neighbor":neighbor,"before":before,"during":during,
                  "retry":retry,"after":after,"before_snapshot":old,"after_snapshot":fresh})
    return {"deferred_commit_rejected":True,"record_and_registry_unchanged":True,"same_process_retry":True}
