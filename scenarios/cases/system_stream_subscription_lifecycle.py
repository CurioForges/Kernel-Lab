"""Prove subscribed events and equally named business contracts stay distinct."""
from collections import Counter
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require

CASE = {
    "id": "system_stream_subscription_lifecycle", "title": "Four subscriptions and same-name business contracts stay independent",
    "families": ["H07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/system_subscription_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}
KINDS = ("LogEvent", "NotifyEvent", "TelemetryEvent", "ObservationEvent")


def wait_for(probe, label):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        result = probe()
        if result:
            return result
        time.sleep(.03)
    raise RuntimeError("subscription fixture checkpoint missing: " + label)


def run(lab):
    for role, handler in (("early", "toggle"), ("late", "toggle"), ("worker", "probe"), ("publisher", "fire")):
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(Path(__file__).resolve().parents[2] / "domains/python/system_subscription_probe.py"),
                                 role],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"fixture attach failed for {role}: {reply}")
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                 .get("data", {}).get("count"), role + " route")
    wait_for(lambda: all((lab.root / f"subscribed-{role}").exists() for role in ("early", "late")),
             "both subscription orderings ready")

    def stream(role):
        try:
            return Counter((r["stream"], r["label"]) for r in jsonl(lab.root / f"streams-{role}.jsonl"))
        except ValueError:
            return Counter()

    def expected(phase):
        # One info LogRecord and one Notify audit log share the message.
        return Counter({("logs", phase): 2, ("notify", phase): 1, ("telemetry", phase): 1,
                        **{("observer", phase + "-" + kind): 1 for kind in KINDS}})

    ids = []
    execution_records = []

    def fire(phase):
        result = require(lab.call("publisher.fire", "Fire", {"label": phase}), "completed")["data"]
        assert len(result["business"]) == len(KINDS)
        for case, kind in zip(result["business"], KINDS, strict=True):
            ident = case["id"]
            marker = "lab-four-streams-" + phase + "-" + kind
            assert case["data"] == {"marker": marker, "kind": kind}, case
            assert case["stages"] == ["sent", "received", "started", "completed"], case
            assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (ident,)) == [("completed",)]
            assert ident not in ids
            ids.append(ident)
            execution_records.append({"id": ident, "type": kind, "marker": marker})

    def toggle(role, enable):
        value = require(lab.call(role + ".toggle", "Toggle", {"enabled": enable}), "completed")["data"]
        assert [r["status"] for r in value["receipts"]] == ["subscribed" if enable else "unsubscribed"] * 4

    fire("initial")
    for role in ("early", "late"):
        wait_for(lambda: stream(role) == expected("initial"), role + " four subscribed streams")
    toggle("early", False)
    fire("off")
    wait_for(lambda: stream("late") == expected("initial") + expected("off"), "late positive control")
    toggle("early", True)
    fire("restored")
    for role in ("early", "late"):
        want = expected("initial") + expected("restored")
        if role == "late":
            want += expected("off")
        wait_for(lambda: sum(stream(role).values()) >= sum(want.values()), role + " after resubscribe")
        assert stream(role) == want, stream(role)
        receipts = jsonl(lab.root / f"receipts-{role}.jsonl")
        assert receipts and all(str(r["target"]).startswith("kernel.") and
                                not str(r["message_id"]).startswith("sys_") for r in receipts), receipts
    assert jsonl(lab.root / "same-name-executions.jsonl") == execution_records
    return {"stream_types": 4, "early_and_late_callbacks": True, "off_phase_delivery": 0,
            "ordinary_business_executions": len(ids), "each_business_call_has_four_stages": True}
