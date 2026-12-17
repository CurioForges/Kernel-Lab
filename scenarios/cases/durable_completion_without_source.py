"""Retain the authoritative completion after the original source can no longer read it."""
import hashlib
import json

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases import source_disconnect
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "durable_completion_without_source",
    "title": "Committed target result survives source reattachment and kernel restart",
    "families": ["D07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py",
                "scenarios/cases/source_disconnect.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "scenarios/terminal_delete_fixture.py", "oracles/ledger.py"],
}


def run(lab):
    witness = source_disconnect.run(lab)
    original = witness["message_id"]
    assert source_disconnect.route_count(lab, "source.begin") == 0
    expected_effect = [{"message_id": original}]
    old_entry = lab.root / "target-stable-entered.jsonl"
    old_effect = lab.root / "target-stable-effect.jsonl"
    assert jsonl(old_entry) == jsonl(old_effect) == expected_effect
    old_files = old_entry.read_bytes(), old_effect.read_bytes()

    def by_id(mid):
        return query(lab.db, "SELECT message_id,source_domain,target,message_type,policy,status,data"
                             " FROM audit WHERE message_id=?", (mid,))

    def expected(mid):
        return (mid, "source", "target.finish", "Finish", "durable", "completed")

    frozen = by_id(original)
    assert len(frozen) == 1 and frozen[0][:6] == expected(original)
    # The independent fixture writes its effect before returning the known result to the Kernel.
    expected_data = {"effect": "done"}
    assert json.loads(frozen[0][6]) == expected_data
    full = query(lab.db, "SELECT * FROM audit WHERE message_id=?", (original,))
    old_pid = lab.p.pid
    source_disconnect.attach(lab, "source", "begin", "reattached")
    assert by_id(original) == frozen and lab.p.pid == old_pid

    abort_owned_kernel(lab, "restart after completed target whose source detached")
    lab.start()
    assert lab.p.pid != old_pid
    assert by_id(original) == frozen
    assert source_disconnect.route_count(lab, "source.begin") == 0
    source_disconnect.attach(lab, "source", "begin", "afterrestart")
    source_disconnect.attach(lab, "target", "finish", "fresh")
    rc, new_result = lab.call("source.begin", "Begin", {})
    assert rc == 0 and new_result["status"] == "completed" and new_result["data"] == {"sent": True}, new_result
    entered = jsonl(lab.root / "target-fresh-entered.jsonl")
    worked = jsonl(lab.root / "target-fresh-effect.jsonl")
    assert len(entered) == 1 and entered == worked and entered[0]["message_id"] != original
    fresh = entered[0]["message_id"]
    fresh_audit = by_id(fresh)
    assert len(fresh_audit) == 1 and fresh_audit[0][:6] == expected(fresh)
    assert json.loads(fresh_audit[0][6]) == expected_data
    assert query(lab.db, "SELECT * FROM audit WHERE message_id=?", (original,)) == full
    assert (old_entry.read_bytes(), old_effect.read_bytes()) == old_files
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and not db["duplicate_terminal"]
    assert db["live"] == db["outbox"] == 0
    return {"source_absent_at_original_completion": True, "audit_unchanged_after_reattach_and_restart": True,
            "original_effects": 1, "fresh_effects": 1, "distinct_kernel_processes": True,
            "canonical_result_sha256": hashlib.sha256(
                json.dumps(expected_data, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "partial_transport_receipt_observed": False}
