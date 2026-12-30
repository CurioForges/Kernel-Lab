"""Reject malformed mixed batches without altering the original active catalog."""
from scenarios.common import require
from scenarios.registration_fixture import ROUTES, attach, handlers

CASE = {
    "id": "registration_reject_atomic", "title": "Registry rejects whole mixed batches with precise diagnostics",
    "families": ["B02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/registration_probe.py", "scenarios/common.py",
                "scenarios/registration_fixture.py"],
}

EXPECTED = {
    "duplicate_name": ("duplicate_handler", "name"),
    "duplicate_type": ("duplicate_handler_message_type", "message_type"),
    "empty_purpose": ("handler_contract_required", "purpose"),
    "zero_version": ("handler_contract_required", "version"),
    "missing_schema": ("handler_contract_required", "data_schema"),
    "missing_example": ("invalid_handler_example", "example/params"),
    "wrong_example": ("invalid_handler_example", "example/result"),
}


def check_rejections(rejections, generation):
    assert set(rejections) == set(EXPECTED), rejections
    for label, (code, field) in EXPECTED.items():
        observed = rejections[label]
        receipt = observed["receipt"]
        assert receipt["status"] == "contract_invalid", observed
        diagnostic = receipt["data"]
        assert diagnostic["error"] == code and diagnostic["field"] == field, diagnostic
        assert diagnostic["target"] == ("contractlab.new_ok" if label == "duplicate_name" else "contractlab.bad"), diagnostic
        assert observed["routes"] == ROUTES and observed["instances"] == [generation] * len(ROUTES), observed


def run(lab):
    before = attach(lab)
    reply = require(lab.call("contractlab.reject_batches", "RejectBatches", {}), "completed")
    replies = reply["data"]["rejections"]
    check_rejections(replies, before["handlers"][0]["instance_id"])
    assert handlers(lab) == before, "accepted generation changed after rejected batches"
    require(lab.call("contractlab.new_ok", "New", {}), "target_invalid")
    assert require(lab.call("contractlab.primary", "First", {}), "completed")["data"] == {"value": "First"}
    return {"checked": replies, "catalog_unchanged": True}
