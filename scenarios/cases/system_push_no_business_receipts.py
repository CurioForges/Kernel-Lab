"""An observing connection receives real system pushes without business receipts."""
from collections import Counter
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.system_stream_subscription_lifecycle import wait_for
from scenarios.common import require

CASE = {
    "id": "system_push_no_business_receipts", "title": "System callbacks do not dispatch business receipts",
    "families": ["H07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/system_receipt_watch.py",
                "domains/python/system_subscription_probe.py", "scenarios/cases/system_stream_subscription_lifecycle.py",
                "oracles/ledger.py", "scenarios/common.py"],
}
PREFIX = "lab-four-streams-"
KINDS = ("LogEvent", "NotifyEvent", "TelemetryEvent", "ObservationEvent")


def run(lab):
    for role, handler, script, args in (
        ("worker", "probe", "system_subscription_probe.py", ["worker"]),
        ("publisher", "fire", "system_subscription_probe.py", ["publisher"]),
        ("watch", "control", "system_receipt_watch.py", []),
    ):
        spec = lab.root / (role + ".json")
        path = Path(__file__).resolve().parents[2] / "domains/python" / script
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(path), *args], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                 .get("data", {}).get("count"), role + " route")
    wait_for((lab.root / "watch-ready").exists, "four subscriptions ready")

    def trace():
        try:
            return jsonl(lab.root / "watch-trace.jsonl")
        except ValueError:
            return []

    controls = {}
    expected_exec = []

    def positive(label, kind):
        receipt = require(lab.call("watch.control", "Control", {"marker": label, "kind": kind}), "completed")["data"]
        mid, payload = receipt["id"], receipt["payload"]
        assert mid not in controls and payload == {"marker": label, "kind": kind}
        rows = query(lab.db, "SELECT logical_id,seq,source_domain,target,message_type,policy,status,data "
                            "FROM audit WHERE message_id=?", (mid,))
        assert len(rows) == 1, (kind, rows)
        logical, seq, source, target, recorded_kind, policy, status, data = rows[0]
        assert (source, target, recorded_kind, policy, status, json.loads(data)) == (
            "watch", "worker.probe", kind, "durable", "completed", payload)
        assert not query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))
        assert not query(lab.db, "SELECT delivery_id FROM kernel_outbox WHERE delivery_id=?", (mid,))
        controls[mid] = (logical, seq, target, payload)
        expected_exec.append({"id": mid, "type": kind, "marker": label})
        return mid

    before = [positive("positive-before-" + kind, kind) for kind in KINDS]
    sent = require(lab.call("publisher.fire", "Fire", {"label": "isolated"}), "completed")["data"]
    external_ids = [x["id"] for x in sent["business"]]
    assert len(set(external_ids)) == 4 and not set(before).intersection(external_ids)

    def tags():
        delivered = []
        for item in trace():
            kind, row = item["kind"], item["row"]
            if kind == "observer":
                marker = row.get("details", {}).get("marker")
            elif kind == "telemetry":
                marker = row.get("marker")
            elif kind in {"logs", "notify"}:
                marker = row.get("message")
            else:
                continue
            delivered.append((kind, marker))
        return Counter(delivered)

    expected = Counter({("logs", PREFIX + "isolated"): 2, ("notify", PREFIX + "isolated"): 1,
                        ("telemetry", PREFIX + "isolated"): 1,
                        **{("observer", PREFIX + "isolated-" + x): 1 for x in KINDS}})
    wait_for(lambda: sum(tags().values()) >= sum(expected.values()), "system-only positive callbacks")
    assert tags() == expected
    after = [positive("positive-after-" + kind, kind) for kind in KINDS]
    assert len(set(before + after + external_ids)) == 12
    final = trace()
    assert tags() == expected
    business_phases = ["sent", "received", "started", "completed"]
    for mid, (logical, seq, target, payload) in controls.items():
        rows = [x["row"] for x in final if x["kind"] == "receipt" and x["row"].get("message_id") == mid]
        assert [r["status"] for r in rows] == business_phases
        assert all((r.get("target"), r.get("logical_id"), r.get("seq")) == (target, logical, seq)
                   for r in rows)
        assert rows[-1]["data"] == payload
    terminal_before = next(i for i, x in enumerate(final) if x["kind"] == "receipt" and
                           x["row"].get("message_id") == before[-1] and x["row"].get("status") == "completed")
    sent_after = next(i for i, x in enumerate(final) if x["kind"] == "receipt" and
                      x["row"].get("message_id") == after[0] and x["row"].get("status") == "sent")
    window = final[terminal_before + 1 : sent_after]
    assert len(window) == sum(expected.values()) and all(x["kind"] != "receipt" for x in window), window
    assert all(x["row"].get("message_id") in controls or
               str(x["row"].get("target", "")).startswith("kernel.") for x in final if x["kind"] == "receipt")
    executions = jsonl(lab.root / "same-name-executions.jsonl")
    assert [x for x in executions if x["id"] not in external_ids] == expected_exec
    assert len(executions) == 12 and len({x["id"] for x in executions}) == 12
    return {"isolated_window_callbacks": len(window), "streams": 4, "business_receipts_in_window": 0,
            "same_label_durable_business_types": list(KINDS), "direct_business_controls": len(controls),
            "business_control_phases": business_phases, "unique_worker_executions": len(executions)}
