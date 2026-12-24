"""One declared type on one ordinary handler, with no fallback for another type."""
import json
from pathlib import Path
import sys
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "registration_single_type_single_handler",
    "title": "One registered handler accepts only its single declared message type",
    "families": ["B01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/typed_discovery_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    role = "typedlab"
    script = Path(__file__).resolve().parents[2] / "domains/python/typed_discovery_probe.py"
    spec = lab.root / "single-type.json"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), role, "1", str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, attached = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0 and attached["ok"], attached
    lab.names.add(role)
    def catalog():
        rc, reply = lab.ctl("handlers", "--domain", role, "--view", "full", "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]
    before = wait_for(lambda: (d if (d := catalog())["count"] == 1 else None), "single route")
    target = role + ".primary"
    row, = before["handlers"]
    expected = {"handler": "primary", "kind": "First", "version": 1}
    assert before["routes"] == [target] and row["status"] == "active"
    assert row["contract"]["messages"] == [{
        "message_type": "First", "params_schema": {"const": {}},
        "data_schema": {"const": {"token": "First"}}, "result_schema": {"const": expected},
        "example": {"params": {}, "data": {"token": "First"}, "result": expected}}]
    good = require(lab.call(target, "First", {"token": "First"}), "completed")
    wrong = require(lab.call(target, "Second", {"token": "First"}), "contract_invalid")
    assert good["data"] == expected
    assert wrong["data"]["error"] == "unsupported_handler_message_type", wrong
    assert good["message_id"] != wrong["message_id"]
    assert jsonl(lab.root / "entered.jsonl") == [{
        "id": good["message_id"], "data": {"token": "First"}, "result": expected}]
    for receipt in (good, wrong):
        audit, = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?",
                       (receipt["message_id"],))
        assert audit[:2] == (target, receipt["status"]) and json.loads(audit[2]) == receipt["data"]
    assert catalog() == before
    lab.save(lab.root / "single-type-evidence.json", {"catalog": before, "positive": good, "negative": wrong})
    return {"declared_types": 1, "registered_handlers": 1, "actual_executions": 1, "unsupported_type_rejected": True}
