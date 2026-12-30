"""Per-request inputs preserve allowed JSON and reject invalid requests before handler entry."""
from oracles.ledger import jsonl
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "message_admission_contract", "title": "Request admission rejects malformed and preserves valid JSON",
    "families": ["B05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/message_contract_probe.py",
                "scenarios/message_contract_fixture.py", "scenarios/common.py", "oracles/ledger.py"],
}

INPUTS = (
    ("known_object", {"type": "Object", "data": {"value": "text"}}, None),
    ("present_null", {"type": "Object", "data": {"value": None}}, None),
    ("root_null", {"type": "Null", "data": None}, None),
    ("primitive", {"type": "Primitive", "data": 42}, None),
    ("missing", {"type": "Object", "data": {}}, ("invalid_handler_input", "data")),
    ("unknown_field", {"type": "Object", "data": {"value": "ok", "unknown": True}}, ("invalid_handler_input", "data")),
    ("invalid_value", {"type": "Object", "data": {"value": 7}}, ("invalid_handler_input", "data")),
    ("null_not_integer", {"type": "Primitive", "data": None}, ("invalid_handler_input", "data")),
    ("wrong_type", {"type": "NotRegistered", "data": {}}, ("unsupported_handler_message_type", "message_type")),
    ("params_not_object", {"type": "Object", "params": [1], "data": {"value": "ok"}},
     ("contract_validation_failed", "params")),
    ("extra_params", {"type": "Object", "params": {"extra": True}, "data": {"value": "ok"}},
     ("invalid_handler_input", "params")),
)


def run(lab):
    attach(lab, "provider", "incoming")
    attach(lab, "client", "send")
    valid = []
    checks = []
    for label, payload, error in INPUTS:
        result = require(lab.call("client.send", "Send", payload), "completed")["data"]["outcome"]
        checks.append({"label": label, "receipt": result})
        lab.save(lab.root / "input-contract-checks.json", checks)
        if error:
            assert result["status"] == "contract_invalid", result
            d = result["data"]
            assert (d["error"], d["field"]) == error and d["target"] == "provider.incoming", result
        else:
            assert result["status"] == "completed" and result["data"] == {"echo": payload["data"]}, result
            valid.append({"id": result["message_id"], "type": payload["type"], "value": payload["data"]})
        assert jsonl(lab.root / "entered.jsonl") == valid, label
    ids = [check["receipt"]["message_id"] for check in checks]
    assert all(ids) and len(set(ids)) == len(INPUTS), ids
    return {"entered": len(valid), "rejected": len(checks) - len(valid)}
