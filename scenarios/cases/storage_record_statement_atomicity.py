"""Verify isolated record-statement failure does not partially mutate SDK storage."""
import json

from oracles.ledger import query
from scenarios.cases.storage_field_registration_atomicity import sql
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_record_statement_atomicity",
    "title": "Real insert, update and delete statement errors preserve record and field state",
    "families": ["F06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "scenarios/storage_fixture.py", "scenarios/cases/storage_field_registration_atomicity.py"],
}
ROLE = "statementstore"
TABLE = "store_statementstore"


def run(lab):
    attach_storage(lab, ROLE)

    def observe():
        return {
            "records": query(lab.db, f"SELECT record_id,message_id,category,params,data,created_at,updated_at "
                                     f"FROM {TABLE} ORDER BY record_id"),
            "fields": query(lab.db, "SELECT field_key,field_column FROM kernel_storage_index_fields "
                                   "WHERE table_name=? ORDER BY field_key,field_column", (TABLE,)),
        }

    def request(kind, params, data=None):
        result, = call(lab, ROLE, op(kind, params, data))
        return result

    success(request("StorageInsert", {"record_id": "control", "category": "proof"}, {"keep": 1}))
    control = observe()["records"][0]
    for verb, kind, data in (("INSERT", "StorageInsert", {"trial_insert": 1}),
                             ("UPDATE", "StorageUpdate", {"trial_update": 2}),
                             ("DELETE", "StorageDelete", None)):
        phase = verb.lower()
        marker = "lab_f06_record_" + phase
        params = {"record_id": "target"}
        if verb == "INSERT":
            params["category"] = "proof"
        elif verb == "UPDATE":
            params["patch"] = True
        subject = "OLD" if verb == "DELETE" else "NEW"
        before = observe()
        sql(lab.db, f"CREATE TRIGGER lab_record_abort AFTER {verb} ON {TABLE} "
                    f"WHEN {subject}.record_id='target' BEGIN SELECT RAISE(ABORT,'{marker}'); END")
        try:
            failed = request(kind, params, data)
            assert failed["status"] == "execution_failed" and marker in json.dumps(failed["data"]), failed
            unchanged = observe()
            assert unchanged == before, (before, unchanged)
            visible = success(request("StorageQuery", {"record_id": "target"}))["items"]
            assert [r["data"] for r in visible] == [json.loads(r[4]) for r in before["records"] if r[0]=="target"]
        finally:
            sql(lab.db, "DROP TRIGGER lab_record_abort")

        passed = request(kind, params, data)
        value = success(passed)
        assert passed["message_id"] != failed["message_id"]
        final = observe()
        assert final["records"][0] == control
        targets = [json.loads(r[4]) for r in final["records"] if r[0] == "target"]
        assert targets == {"INSERT": [{"trial_insert": 1}], "UPDATE": [{"trial_insert": 1, "trial_update": 2}],
                           "DELETE": []}[verb], final
        assert [r["data"] for r in success(request("StorageQuery", {"record_id": "target"}))["items"]] == targets
        lab.save(lab.root / f"record-{phase}.json",
                 {"before": before, "after_failure": unchanged, "after_retry": final,
                  "failed": failed, "retry": passed, "retry_result": value})
    assert query(lab.db, "PRAGMA integrity_check") == [("ok",)]
    return {"statement_failures": ["insert", "update", "delete"], "same_process_recovery": True}
