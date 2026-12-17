"""A terminal COMMIT failure does not rewrite an unrelated previously committed result."""
import json

from oracles.ledger import query
from scenarios.cases.terminal_deferred_commit_failure import run as check_failed_commit
from scenarios.storage_fixture import attach_storage, op

CASE = {
    "id": "failed_commit_preserves_prior_success",
    "title": "Failed SQLite COMMIT publishes no new success and preserves an old result",
    "families": ["E04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/storage_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/recovery_fixture.py",
                "scenarios/storage_fixture.py", "scenarios/cases/terminal_deferred_commit_failure.py"],
}


def run(lab):
    role = "unrelatedstore"
    attach_storage(lab, role)
    action = op("StorageInsert", {"record_id": "prior", "category": "proof"}, {"value": "intact"})
    rc, original = lab.call(role + ".ops", "StorageOps", {"ops": [action]})
    assert rc == 0 and original["status"] == "completed"
    nested, = original["data"]["receipts"]
    assert nested["status"] == "completed" and nested["data"]["inserted"]
    mid = original["message_id"]
    full = query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,))
    assert len(full) == 1
    audit, = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
    assert audit[0] == "completed" and json.loads(audit[1]) == original["data"]
    stored = query(lab.db, "SELECT * FROM store_unrelatedstore")
    assert len(stored) == 1

    measured = check_failed_commit(lab)
    assert measured["terminal_not_published"] and measured["started_and_outbox_preserved"]
    assert query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,)) == full
    assert query(lab.db, "SELECT * FROM store_unrelatedstore") == stored

    lookup = op("StorageQuery", {"record_id": "prior", "category": "proof"})
    rc, control = lab.call(role + ".ops", "StorageOps", {"ops": [lookup]})
    assert rc == 0 and control["status"] == "completed" and control["message_id"] != mid
    r, = control["data"]["receipts"]
    assert r["status"] == "completed"
    item, = r["data"]["items"]
    assert item["record_id"] == "prior" and item["data"] == {"value": "intact"}
    assert query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,)) == full
    assert query(lab.db, "SELECT * FROM store_unrelatedstore") == stored
    return {"failed_commit": measured, "prior_complete_audit_unchanged": True,
            "prior_storage_row_unchanged": True, "unrelated_public_read_after_fault": True}
