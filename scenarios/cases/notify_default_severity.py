"""Omitting severity uses info without modifying the Notify payload."""
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.notify_telemetry_semantics import wait_for
from scenarios.common import require

CASE = {
    "id": "notify_default_severity", "title": "Default notification severity with explicit warning control",
    "families": ["H13"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/notify_default_severity_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/notify_telemetry_semantics.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}

def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/notify_default_severity_probe.py"
    for role in ("listener", "publisher"):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
    wait_for(lambda: (lab.root / "default-notify-ready").is_file(), "notify subscriber ready")
    wait_for(lambda: lab.ctl("handlers", "--target", "publisher.fire", "--json")[1]
             .get("data", {}).get("count"), "publisher route active")
    expected_params = [{"channel": "lab"}, {"channel": "lab", "severity": "warning"}]
    body = {"message": "lab-default-severity", "detail": [0, False, None, "\u96ea"]}
    callback_file = lab.root / "default-notify-callbacks.jsonl"

    def callbacks():
        try:
            return jsonl(callback_file) if callback_file.exists() else []
        except ValueError:
            return []

    receipts = []
    expected = []
    for explicit, severity, params in zip((False, True), ("info", "warning"), expected_params):
        receipt = require(lab.call("publisher.fire", "Fire", {"explicit": explicit}), "completed")
        assert receipt["data"] == {"status": "delivered", "notification_type": "LabNotice", "source": "publisher"}, receipt
        receipts.append(receipt["message_id"])
        expected.append({"notification_type": "LabNotice", "source_domain": "publisher", "severity": severity,
                         "message": body["message"], "params": params, "details": body})
        assert wait_for(lambda: (records if len(records := callbacks()) >= len(expected) else None),
                        "notify callback") == expected
    assert jsonl(lab.root / "default-notify-requests.jsonl") == [
        {"params": params, "data": body} for params in expected_params]

    def audit():
        rows = query(lab.db, "SELECT level,component,message FROM hub_logs WHERE layer='NOTIFY' AND message=?",
                     (body["message"],))
        return rows if len(rows) >= 2 else None

    assert sorted(wait_for(audit, "notify history")) == [
        ("INFO", "publisher", body["message"]), ("WARNING", "publisher", body["message"])]
    for mid in receipts:
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            ("publisher.fire", "completed")]
    assert callbacks() == expected
    return {"default_severity": "info", "explicit_severity": "warning", "receipts": receipts}
