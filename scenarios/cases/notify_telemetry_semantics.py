"""Check supported system-stem controls and stream data against independent expectations."""
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "notify_telemetry_semantics", "title": "Notify audit, telemetry payload and no replay to a reattached subscriber",
    "families": ["H07", "H13"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/notify_telemetry_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py"],
}


def wait_for(probe, description):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        data = probe()
        if data:
            return data
        time.sleep(.025)
    raise RuntimeError("system stream checkpoint not reached: " + description)


def attach(lab, role, route):
    path = lab.root / (role + ".json")
    lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/notify_telemetry_probe.py"),
                             role, str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"fixture attach failed: {result}")
    lab.names.add(role)
    wait_for(lambda: lab.ctl("handlers", "--target", role + "." + route, "--json")[1]
             .get("data", {}).get("count"), role + " registered")
    return result["data"]["pid"]


def run(lab):
    def fire(case):
        return require(lab.call("publisher.fire", "Fire", {"case": case}), "completed")["data"]

    def subscribed(n):
        marker = lab.root / "subscriptions.count"
        return marker.exists() and marker.read_text() == str(n)

    def records():
        try:
            return jsonl(lab.root / "system-events.jsonl")
        except ValueError:
            return []

    original_pid = attach(lab, "listener", "health")
    attach(lab, "publisher", "fire")
    wait_for(lambda: subscribed(1), "first subscription")
    expected = [
        {"stream": "notify", "event": {"notification_type": "LabAlert", "source_domain": "publisher",
         "severity": "warning", "message": "lab-system-rich",
         "details": {"message": "lab-system-rich", "detail": {"ok": False, "values": [1, None, "汉字"]}},
         "params": {"severity": "warning", "channel": "lab"}}},
        {"stream": "telemetry", "event": {"metric_name": "LabGauge", "source_domain": "publisher",
         "value": 42, "tags": ["lab"]}},
        {"stream": "telemetry", "event": {"metric_name": "LabPrimitive", "source_domain": "publisher",
         "params": {"unit": "count"}, "data": 9}},
    ]
    for label, kind, status in (("rich", "LabAlert", "delivered"), ("object", "LabGauge", "recorded"),
                                ("primitive", "LabPrimitive", "recorded")):
        key = "notification_type" if label == "rich" else "telemetry_type"
        receipt = fire(label)
        assert receipt == {"status": status, key: kind, "source": "publisher"}, receipt
        # Observe each prior stream item before the next action, without assuming
        # cross-stream ordering guarantees from separate asynchronous producers.
        index = ("rich", "object", "primitive").index(label)
        item = expected[index]
        wait_for(lambda: item in records(), label + " subscriber event")
    assert fire("control") == {"status": "subscribed", "target": "kernel.telemetry"}
    assert fire("control_undo") == {"status": "unsubscribed", "target": "kernel.telemetry"}

    def list_listener():
        rc, reply = lab.ctl("list")
        assert rc == 0 and reply["ok"], reply
        return [d["pid"] for d in reply["data"]["domains"] if d["domain_id"] == "listener"]

    assert list_listener() == [original_pid] and has_running_pid(original_pid)
    before = records()
    assert before == expected
    rc, reply = lab.ctl("detach", "listener")
    assert rc == 0 and reply["ok"], reply
    lab.names.remove("listener")
    wait_for(lambda: not has_running_pid(original_pid), "original listener stopped")
    assert not list_listener()
    assert fire("unobserved") == {"status": "delivered", "notification_type": "LabDetached", "source": "publisher"}
    assert records() == before
    lab.save(lab.root / "listener-detached.json", {"original_pid": original_pid,
             "old_pid_alive": has_running_pid(original_pid), "listener_pids": list_listener(),
             "callbacks_while_detached": records()})
    new_pid = attach(lab, "listener", "health")
    assert new_pid != original_pid and list_listener() == [new_pid]
    wait_for(lambda: subscribed(2), "reconnected subscriber")
    assert fire("default") == {"status": "delivered", "notification_type": "LabInfo", "source": "publisher"}
    reconnect = {"stream": "notify", "event": {"notification_type": "LabInfo", "source_domain": "publisher",
                 "severity": "info", "message": "lab-system-default",
                 "details": {"text": "lab-system-default", "message": "unused-fallback"},
                 "params": {"level": "info"}}}
    wait_for(lambda: reconnect in records(), "post-reconnect positive control")
    assert records() == [*expected, reconnect], records()

    def audit():
        rows = query(lab.db, "SELECT level,component,message FROM hub_logs "
                     "WHERE layer='NOTIFY' AND message LIKE 'lab-system-%'")
        return rows if len(rows) >= 3 else None

    assert sorted(wait_for(audit, "three notification audit rows")) == sorted([
        ("WARNING", "publisher", "lab-system-rich"), ("ERROR", "publisher", "lab-system-detached"),
        ("INFO", "publisher", "lab-system-default"),
    ])
    assert not query(lab.db, "SELECT message FROM hub_logs WHERE message IN ('LabGauge','LabPrimitive')")
    return {"live_notify": 2, "live_telemetry": 2, "notification_audit": 3,
            "listener_stopped_for_unobserved_event": True, "ack_without_subscriber": True, "replayed_on_reattach": False, "controls_not_telemetry": 2}
