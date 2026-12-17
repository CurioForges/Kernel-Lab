"""Independent post-commit recovery witnesses for three co-located facilities."""
import hashlib
import json
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.log_mode_isolation import attach, wait_for
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "compound_committed_facilities",
    "title": "Committed log, C4 object and durable receipt survive an isolated process restart",
    "families": ["M03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/log_mode_probe.py",
                "oracles/ledger.py", "scenarios/cases/log_mode_isolation.py", "scenarios/common.py",
                "scenarios/terminal_delete_fixture.py", "scenarios/recovery_fixture.py",
                "oracles/recovery.py", "oracles/transaction_fault.py"],
}


def run(lab):
    lab.attach("worker0")
    attach(lab, "logalpha", "emit")
    expected_bytes = bytes(range(256)) * 32768
    expected_object = {"size": len(expected_bytes), "sha256": hashlib.sha256(expected_bytes).hexdigest()}
    obj = require(lab.call("worker0.file", "File", {"write": True}), "completed")
    assert obj["data"] == expected_object
    require(lab.call("logalpha.emit", "Emit", {}), "completed")
    before = require(lab.echo("committed-before-restart"), "completed")
    mid = before["message_id"]
    expected_result = {"id": "committed-before-restart", "role": "worker0", "generation": "old"}
    assert before["data"] == expected_result

    def log_rows():
        return query(lab.db, "SELECT id,message,source_domain,level,layer FROM hub_logs "
                             "WHERE message LIKE ? ORDER BY id", ("lab-mode-check-logalpha-%",))

    def object_row():
        row, = query(lab.db, "SELECT object_id,physical_path,size FROM objects "
                             "WHERE owner=? AND virtual_path=?", ("worker0", "probe.bin"))
        ident, path, size = row
        file = Path(path).resolve(strict=True)
        assert file.parent == (lab.root / "objects" / "worker0").resolve()
        assert file.name == ident and size == len(expected_bytes) and file.read_bytes() == expected_bytes
        return row

    def audit_rows():
        return query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (mid,))

    def business_effects():
        return jsonl(lab.root / "worker0-executions.jsonl")

    logs = wait_for(lambda: (rows if len(rows := log_rows()) >= 4 else None), "four committed log rows")
    assert {(msg, domain, level, layer) for _, msg, domain, level, layer in logs} == {
        (f"lab-mode-check-logalpha-{label}", "logalpha", level, layer)
        for label, level, layer in (("normal", "INFO", "DOMAIN"), ("final", "INFO", "DOMAIN"),
                                    ("stdout", "INFO", "SUBPROCESS"), ("stderr", "WARNING", "SUBPROCESS"))
    } and len(logs) == 4
    item = object_row()
    audit = audit_rows()
    assert len(audit) == 1 and audit[0][:2] == ("worker0.echo", "completed")
    assert json.loads(audit[0][2]) == expected_result
    effects = business_effects()
    assert effects == [{**expected_result, "message_id": mid, "mode": "echo"}]

    for domain in ("worker0", "logalpha"):
        rc, reply = lab.ctl("detach", domain)
        assert rc == 0, reply
        lab.names.remove(domain)
    old = lab.p
    def checkpoint():
        assert log_rows() == logs and object_row() == item and audit_rows() == audit
        assert business_effects() == effects

    checkpoint()
    method = abort_owned_kernel(lab, "isolated compound post-commit checkpoint")
    assert old.returncode and old.poll() is not None
    lab.start()
    assert lab.p is not old and lab.p.poll() is None
    rc, listing = lab.ctl("list")
    assert rc == 0 and not listing["data"]["domains"], listing
    checkpoint()

    lab.attach("worker0")
    attach(lab, "listener", "history")
    history = require(lab.call("listener.history", "History", {}), "completed")["data"]
    assert history["total"] == 4 and not history["has_more"], history
    assert {(r["id"], r["message"], r["source_domain"], r["level"], r["layer"])
            for r in history["logs"]} == set(logs)
    cold_read = require(lab.call("worker0.file", "File", {"write": False}), "completed")
    assert cold_read["data"] == expected_object
    checkpoint()
    fresh = require(lab.echo("new-after-restart"), "completed")
    assert fresh["message_id"] != mid
    assert len(business_effects()) == 2 and business_effects()[0] == effects[0]
    assert business_effects()[1]["message_id"] == fresh["message_id"]
    assert audit_rows() == audit
    return {"process_exit": {"kind": method, "exit": old.returncode, "old_pid": old.pid, "new_pid": lab.p.pid},
            "committed_log_ids": [r[0] for r in logs], "retained_object": expected_object,
            "original_durable_id": mid, "fresh_durable_id": fresh["message_id"], "original_effects": 1}

