"""A voluntary SDK exit ends a real subscription without removing its peer."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.notify_telemetry_semantics import wait_for
from scenarios.common import require

CASE = {
    "id": "notify_subscriber_sdk_exit",
    "title": "Voluntary Python SDK exit releases its own Notify subscription",
    "families": ["H07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/notify_subscriber_exit_probe.py",
                "oracles/ledger.py", "scenarios/common.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/notify_telemetry_semantics.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/notify_subscriber_exit_probe.py"
    pids = {}

    def count(role, handler):
        rc, reply = lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]["count"]

    for role, handler in (("subject", "health"), ("peer", "health"), ("publisher", "fire")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), role], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and reply["ok"], reply
        pids[role] = reply["data"]["pid"]
        lab.names.add(role)
        wait_for(lambda: count(role, handler) == 1, role + " route ready")
    assert len(set(pids.values())) == 3

    def marker(name):
        path = lab.root / name
        return wait_for(lambda: path.is_file() and json.loads(path.read_bytes()), name)

    def notification(role, n):
        path = lab.root / f"{role}-callbacks.jsonl"
        def complete_rows():
            raw = path.read_bytes() if path.is_file() else b""
            return jsonl(path) if raw.endswith(b"\n") and raw.count(b"\n") >= n else None
        return wait_for(complete_rows, f"{role} {n} notifications")

    for role in ("subject", "peer"):
        assert marker(role + "-subscribed.json") == {"pid": pids[role]}
        assert has_running_pid(pids[role])

    ids = []
    def fire(phase):
        reply = require(lab.call("publisher.fire", "Fire", {"phase": phase}), "completed")
        assert reply["data"] == {"status": "delivered", "notification_type": "LabSdkExitNotice",
                                 "source": "publisher"}, reply
        ids.append(reply["message_id"])

    def event(phase):
        message = "lab-sdk-exit-" + phase
        return {"notification_type": "LabSdkExitNotice", "source_domain": "publisher", "severity": "info",
                "message": message, "params": {"channel": "lab"}, "details": {"message": message}}

    fire("before")
    assert notification("subject", 1) == notification("peer", 1) == [event("before")]
    (lab.root / "subject-exit").touch(exist_ok=False)
    assert marker("subject-sdk-returned.json") == {"pid": pids["subject"], "normal": True}
    wait_for(lambda: not has_running_pid(pids["subject"]), "only subject process exited")
    wait_for(lambda: count("subject", "health") == 0, "subject route removed without detach")
    lab.names.discard("subject")
    assert count("peer", "health") == 1 and has_running_pid(pids["peer"])
    fire("after")
    assert notification("peer", 2) == [event("before"), event("after")]
    assert notification("subject", 1) == [event("before")]
    assert len(set(ids)) == 2
    for mid in ids:
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            ("publisher.fire", "completed"),
        ]
    def paired_logs():
        rows = query(lab.db, "SELECT message FROM hub_logs WHERE layer='NOTIFY' AND component='publisher' "
                       "AND message LIKE 'lab-sdk-exit-%'")
        return rows if len(rows) >= 2 else None
    assert sorted(wait_for(paired_logs, "published notification history")) == [
        ("lab-sdk-exit-after",), ("lab-sdk-exit-before",),
    ]
    lab.save(lab.root / "subscriber-exit-evidence.json", {"pids": pids, "message_ids": ids,
             "subject_route_after": 0, "peer_route_after": 1, "subject_pid_running_after": False})
    return {"subject_callbacks": 1, "peer_callbacks": 2, "ordinary_sdk_exit": True}
