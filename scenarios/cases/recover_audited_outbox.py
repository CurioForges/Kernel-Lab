"""Recover one stale outbox row copied from this experiment's successful request."""
import json
import sqlite3
import subprocess
from contextlib import closing

from oracles.ledger import jsonl, query
from scenarios.cases.source_disconnect import attach, eventually

CASE = {
    "id": "recover_audited_outbox", "title": "Recover an already-audited stale delivery",
    "families": ["D08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py",
                "scenarios/cases/source_disconnect.py", "scenarios/recovery_fixture.py",
                "scenarios/common.py", "oracles/ledger.py"],
}


def run(lab):
    attach(lab, "target", "finish", "original")
    entered = lab.root / "target-original-entered.jsonl"
    effected = lab.root / "target-original-effect.jsonl"
    args = lab.call_args("target.finish", "Finish", {})
    caller = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        mid = eventually(lambda: next((r["message_id"] for r in jsonl(entered)), None),
                         "original target entered")
        columns = "id,channel,delivery_id,priority,seq,frame"
        def pending():
            return query(lab.db, f"SELECT {columns} FROM kernel_outbox WHERE delivery_id=?", (mid,))
        def audit():
            return query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
        def live():
            return query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))
        eventually(lambda: live() == [("started",)], "original Started persisted")
        original = pending()
        assert len(original) == 1 and not audit() and not effected.exists()
        (lab.root / "release-worker").touch(exist_ok=False)
        out, _ = caller.communicate(timeout=15)
        receipt = json.loads(out)
        assert caller.returncode == 0 and receipt["status"] == "completed", receipt
        assert receipt["message_id"] == mid
        completed = audit()
        assert len(completed) == 1 and completed[0][0] == "completed", completed
        assert json.loads(completed[0][1]) == receipt["data"] == {"effect": "done"}, completed
        assert not live() and not pending()
        assert jsonl(entered) == jsonl(effected) == [{"message_id": mid}]
    finally:
        if caller.poll() is None:
            caller.kill()
            caller.communicate(timeout=5)

    lab.close()
    # Simulate stale storage state offline in the isolated lab database only.
    with closing(sqlite3.connect(lab.db, timeout=5)) as c:
        c.execute(f"INSERT INTO kernel_outbox ({columns}) VALUES (?,?,?,?,?,?)", original[0])
        c.commit()
    assert pending() == original and not live() and audit() == completed
    lab.save(lab.root / "before-stale-recovery.json",
             {"message_id": mid, "audit": completed, "stale_count": 1, "live_count": 0})
    lab.start()
    assert not pending() and not live() and audit() == completed
    attach(lab, "target", "finish", "replacement")
    rc, fresh = lab.call("target.finish", "Finish", {})
    assert rc == 0 and fresh["status"] == "completed" and fresh["message_id"] != mid, fresh
    replacement = [{"message_id": fresh["message_id"]}]
    for suffix in ("entered", "effect"):
        assert jsonl(lab.root / ("target-replacement-" + suffix + ".jsonl")) == replacement
    assert jsonl(entered) == jsonl(effected) == [{"message_id": mid}]
    assert not pending() and not live() and audit() == completed
    return {"fixture": "audit_terminal_without_live_with_outbox", "stale_before": 1,
            "stale_after": 0, "completed_audit_unchanged": True, "old_effects": 1,
            "new_effects": 1}
