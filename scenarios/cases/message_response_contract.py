"""Distinguish application failure, SDK exception fallback and Kernel result validation."""
import json

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "message_response_contract", "title": "Business errors and invalid successful results are distinct",
    "families": ["B06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/message_contract_probe.py",
                "scenarios/message_contract_fixture.py", "scenarios/common.py", "oracles/ledger.py"],
}

MODES = {"business": "execution_failed", "exception": "execution_failed",
         "wrong_result": "response_contract_invalid", "effect_then_wrong": "response_contract_invalid",
         "normal": "completed"}


def run(lab):
    attach(lab, "provider", "outgoing")
    expected = []
    checks = {}
    for mode, status in MODES.items():
        receipt = require(lab.call("provider.outgoing", "Run", {"mode": mode}), status)
        checks[mode] = receipt
        lab.save(lab.root / "response-contract-checks.json", checks)
        data = receipt["data"]
        if mode == "business":
            assert data == {"custom": "declined", "detail": {"retry": False}}, data
        elif mode == "exception":
            assert data == {"error": "handler_exception", "reason": "synthetic fixture exception"}, data
        elif status == "response_contract_invalid":
            assert (data["target"], data["message_type"], data["field"]) == ("provider.outgoing", "Run", "result"), data
        else:
            assert data == {"ok": True}
        mid = receipt["message_id"]
        row, = query(lab.db, "SELECT target,message_type,status,data FROM audit WHERE message_id=?", (mid,))
        assert row[:3] == ("provider.outgoing", "Run", status) and json.loads(row[3]) == data, row
        assert query(lab.db, "SELECT COUNT(*) FROM messages WHERE message_id=?", (mid,)) == [(0,)]
        assert receipt["target"] == "provider.outgoing" and receipt["policy"] == "durable"
        expected.append({"id": mid, "mode": mode})
    assert len({x["id"] for x in expected}) == len(MODES)
    assert jsonl(lab.root / "entered.jsonl") == expected, "duplicate invocation or missing handler execution"
    assert jsonl(lab.root / "effect.jsonl") == [{"id": checks["effect_then_wrong"]["message_id"]}]
    return {"statuses": MODES, "entries": len(expected), "effect_count": 1}
