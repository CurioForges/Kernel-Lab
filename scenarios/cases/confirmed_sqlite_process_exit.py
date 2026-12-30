"""Process-exit control for confirmed SQLite data; not a power-loss experiment."""
import json

from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id": "confirmed_sqlite_process_exit",
    "title": "Confirmed SQLite rows and receipt survive abrupt process exit",
    "families": ["M09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/terminal_delete_fixture.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    def audit(mid):
        return query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,))

    def stored(name):
        return query(lab.db, "SELECT record_id,category,message_id,data FROM store_worker0 WHERE record_id=?", (name,))

    def file_identity():
        s = lab.db.stat()
        assert s.st_ino
        return [s.st_dev, s.st_ino]

    _, attached = lab.attach("worker0", "before")
    worker_pid = attached["data"]["pid"]
    first = require(lab.echo("confirmed-before-exit", "store"), "completed")
    mid = first["message_id"]
    receipts, records = audit(mid), stored("confirmed-before-exit")
    (status, payload), = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
    assert len(receipts) == 1 and status == "completed" and json.loads(payload) == first["data"]
    stored_row, = records
    assert stored_row[:2] == ("confirmed-before-exit", "proof")
    assert json.loads(stored_row[3]) == {"id": "confirmed-before-exit"}
    prior_trace = executions(lab.root)
    assert [r["message_id"] for r in prior_trace] == [mid]
    before = snapshot(lab.db)
    assert before["live"] == before["outbox"] == 0 and not before["duplicate_terminal"]
    old = lab.p
    identity = file_identity()
    journal_mode, = query(lab.db, "PRAGMA journal_mode")
    lab.save(lab.root / "sqlite-before-exit.json", {"kernel_pid": old.pid, "worker_pid": worker_pid,
        "message_id": mid, "file_identity": identity, "journal_mode": journal_mode[0],
        "audit": receipts, "storage": records})
    termination = abort_owned_kernel(lab, "confirmed SQLite process-exit control")
    assert old.poll() is not None and not has_running_pid(old.pid)
    assert file_identity() == identity and audit(mid) == receipts
    lab.start()
    assert lab.p.pid != old.pid and file_identity() == identity
    assert audit(mid) == receipts and stored("confirmed-before-exit") == records
    lab.attach("worker0", "after")
    items = require(lab.call("worker0.read", "Read", {}), "completed")["data"]["items"]
    assert [(r["record_id"], r["data"]) for r in items] == [
        ("confirmed-before-exit", {"id": "confirmed-before-exit"})]
    assert executions(lab.root) == prior_trace
    fresh = require(lab.echo("fresh-after-exit", "store"), "completed")
    assert fresh["message_id"] != mid
    assert [r["message_id"] for r in executions(lab.root)] == [mid, fresh["message_id"]]
    assert audit(mid) == receipts and stored("confirmed-before-exit") == records
    after = snapshot(lab.db)
    assert after["integrity"] == [("ok",)] and after["live"] == after["outbox"] == 0 and not after["duplicate_terminal"]
    lab.save(lab.root / "sqlite-after-exit.json", {"kernel_pid": lab.p.pid, "file_identity": file_identity(),
        "audit": audit(mid), "storage": stored("confirmed-before-exit"), "fresh_id": fresh["message_id"],
        "termination": termination, "cache_or_power_model_measured": False})
    return {"process_exit": termination, "same_database": True, "confirmed_rows_preserved": True,
            "fresh_call": True, "virtual_machine_power_loss": False}

