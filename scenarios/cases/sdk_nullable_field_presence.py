"""Matched ordinary SDK inputs distinguish null, omission, and an allowed string."""
import json

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "sdk_nullable_field_presence",
    "title": "SDK nullable required field distinguishes explicit null from omission",
    "families": ["B05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/message_contract_probe.py",
                "scenarios/message_contract_fixture.py", "scenarios/common.py", "oracles/ledger.py"],
}


def run(lab):
    attach(lab, "provider", "incoming")
    attach(lab, "client", "send")
    entries = []
    checks = {}
    for label, value in (("explicit_null", {"value": None}), ("absent", {}),
                         ("allowed_nonnull", {"value": "ok"})):
        reply = require(lab.call("client.send", "Send", {"type": "Object", "data": value}),
                        "completed")["data"]["outcome"]
        checks[label] = reply
        lab.save(lab.root / "nullable-inputs.json", checks)
        if label == "absent":
            assert reply["status"] == "contract_invalid", reply
            details = reply["data"]
            assert (details["error"], details["field"], details["target"]) == (
                "invalid_handler_input", "data", "provider.incoming"), reply
        else:
            assert reply["status"] == "completed" and reply["data"] == {"echo": value}, reply
            entries.append({"id": reply["message_id"], "type": "Object", "value": value})
            rows = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?",
                         (reply["message_id"],))
            assert len(rows) == 1 and (rows[0][0], json.loads(rows[0][1])) == (
                "completed", reply["data"]), rows
        assert jsonl(lab.root / "entered.jsonl") == entries
    assert len({reply["message_id"] for reply in checks.values()}) == 3
    return {"target": "provider.incoming", "type": "Object", "field": "value",
            "accepted": ["explicit_null", "allowed_nonnull"], "rejected": ["absent"]}
