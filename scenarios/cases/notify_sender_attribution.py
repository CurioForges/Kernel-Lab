"""Attribute real Notify and Telemetry events and separate acceptance from callback."""
from oracles.ledger import jsonl, query
from scenarios.cases.notify_telemetry_semantics import attach, wait_for
from scenarios.common import require

CASE = {
    "id": "notify_sender_attribution",
    "title": "Two registered stream publishers and Notify before the first subscriber",
    "families": ["H13"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/notify_telemetry_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/notify_telemetry_semantics.py"],
}


def run(lab):
    event_path = lab.root / "system-events.jsonl"
    subscription_marker = lab.root / "subscriptions.count"

    def fire(role, label):
        return require(lab.call(role + ".fire", "Fire", {"case": label}), "completed")["data"]

    def read_events():
        try:
            return jsonl(event_path)
        except ValueError:
            return []

    for role in ("publisher", "publisher2"):
        attach(lab, role, "fire")
    assert not subscription_marker.exists() and not event_path.exists()
    assert fire("publisher2", "unobserved") == {
        "status": "delivered", "notification_type": "LabDetached", "source": "publisher2"}
    assert not event_path.exists()

    attach(lab, "listener", "health")
    wait_for(lambda: subscription_marker.exists() and subscription_marker.read_text() == "1",
             "first listener subscription")
    expected = []
    for role in ("publisher", "publisher2"):
        assert fire(role, "rich") == {
            "status": "delivered", "notification_type": "LabAlert", "source": role}
        expected.append({"stream": "notify", "event": {
            "notification_type": "LabAlert", "source_domain": role, "severity": "warning",
            "message": "lab-system-rich", "params": {"severity": "warning", "channel": "lab"},
            "details": {"message": "lab-system-rich", "detail": {"ok": False, "values": [1, None, "\u8be6\u60c5"]}}}})
        wait_for(lambda: expected[-1] in read_events(), role + " notify callback")
        assert fire(role, "primitive") == {
            "status": "recorded", "telemetry_type": "LabPrimitive", "source": role}
        expected.append({"stream": "telemetry", "event": {
            "metric_name": "LabPrimitive", "source_domain": role, "params": {"unit": "count"}, "data": 9}})
        wait_for(lambda: expected[-1] in read_events(), role + " telemetry callback")
    assert read_events() == expected
    expected_audit = [("WARNING", "publisher", "lab-system-rich"),
                      ("WARNING", "publisher2", "lab-system-rich"),
                      ("ERROR", "publisher2", "lab-system-detached")]

    def audit():
        items = query(lab.db, "SELECT level,component,message FROM hub_logs "
                      "WHERE layer='NOTIFY' AND message LIKE 'lab-system-%'")
        return items if len(items) >= len(expected_audit) else None

    assert sorted(wait_for(audit, "publisher audit")) == sorted(expected_audit)
    return {"publishers": 2, "callback_events": 4, "notify_audit": 3,
            "notify_before_first_subscriber": "delivered_without_callback"}
