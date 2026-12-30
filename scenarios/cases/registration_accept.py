"""Use the native control plane and SDK to exercise a valid multi-contract batch."""
from scenarios.common import require
from scenarios.registration_fixture import attach

CASE = {
    "id": "registration_accept", "title": "Python registration accepts multiple handlers, types and versions",
    "families": ["B01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/registration_probe.py", "scenarios/common.py",
                "scenarios/registration_fixture.py"],
}


def run(lab):
    registered = attach(lab)
    rows = {row["handler"]: row for row in registered["handlers"]}
    expected = {"primary": (2, {"First", "Second"}), "aux": (1, {"Aux"})}
    replies = []
    for handler, (version, types) in expected.items():
        row = rows[handler]
        contract = row.get("contract", {})
        assert contract.get("version") == version, row
        assert {message["message_type"] for message in contract.get("messages", [])} == types, row
        for kind in sorted(types):
            declared = next(message for message in contract['messages'] if message['message_type'] == kind)
            assert declared['example'] == {'params': {}, 'data': {}, 'result': {'value': kind}}, declared
            reply = require(lab.call(f"contractlab.{handler}", kind, {}), "completed")
            assert reply["data"] == {"value": kind}, reply
            replies.append(reply["message_id"])
    assert len(set(replies)) == 3, replies
    return {"registered": sorted(rows), "distinct_completed_calls": len(replies)}
