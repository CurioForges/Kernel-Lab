"""Check that live textual handler help does not execute its published example."""
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "text_handler_example",
    "title": "Live text handler help does not execute the advertised example",
    "families": ["B09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/message_contract_probe.py",
                "scenarios/message_contract_fixture.py", "scenarios/common.py", "oracles/ledger.py"],
}


def run(lab):
    attach(lab, "provider", "incoming")
    rc, h = lab.ctl("handlers", "--view", "full", "--target", "provider.incoming",
                    "--message-type", "Primitive")
    assert rc == 0, h
    boundary = "provider.incoming"
    text = h["stdout"]
    assert boundary in text and "Primitive" in text and "42" in text, h
    assert not jsonl(lab.root / "entered.jsonl"), "help executed the business example"
    assert not query(lab.db, "SELECT message_id FROM audit WHERE target=?", (boundary,))
    reply = require(lab.call(boundary, "Primitive", 42), "completed")
    assert reply["data"] == {"echo": 42}, reply
    mid = reply["message_id"]
    assert jsonl(lab.root / "entered.jsonl") == [{"id": mid, "type": "Primitive", "value": 42}]
    assert query(lab.db, "SELECT message_id,status FROM audit WHERE target=?", (boundary,)) == [(mid, "completed")]
    lab.save(lab.root / "help-control.json", {"help_contains_example": True, "completed_id": mid})
    return {"help_executions": 0, "explicit_control_executions": 1}
