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

    def toggle(role, enable, stream_name=None):
        args = {"enabled": enable}
        if stream_name is not None:
            args["stream"] = stream_name
        value = require(lab.call(role + ".toggle", "Toggle", args), "completed")["data"]
        count = 4 if stream_name is None else 1
        assert [r["status"] for r in value["receipts"]] == ["subscribed" if enable else "unsubscribed"] * count

    roles = ("early", "late")
    wanted = {role: expected("initial") for role in roles}

    def verify(phase):
        for role in roles:
            # Overcount also terminates the wait, so a forbidden event is an
            # assertion failure, not an infrastructure checkpoint timeout.
            wait_for(lambda: sum(stream(role).values()) >= sum(wanted[role].values()),
                     role + " positive deliveries at " + phase)
            assert stream(role) == wanted[role], (role, phase, stream(role), wanted[role])

    fire("initial")
    verify("initial")
    toggle("early", False)
    fire("all-off")
    wanted["late"].update(expected("all-off"))
    verify("all-off")
    toggle("early", True)
    fire("all-restored")
    for role in roles:
        wanted[role].update(expected("all-restored"))
    verify("all-restored")

    witnessed = []
    for role, other in (roles, roles[::-1]):
        for stream_name in ("logs", "notify", "telemetry", "observer"):
            toggle(role, False, stream_name)
            off = role + "-" + stream_name + "-off"
            fire(off)
            produced = expected(off)
            wanted[other].update(produced)
            wanted[role].update({k: v for k, v in produced.items() if k[0] != stream_name})
            verify(off)
            toggle(role, True, stream_name)
            restored = role + "-" + stream_name + "-restored"
            fire(restored)
            for client in roles:
                wanted[client].update(expected(restored))
            verify(restored)
            witnessed.append({"callback_order": role, "stream": stream_name,
                              "while_off": "other_three_and_peer_delivered",
                              "after_resubscribe": "all_four_delivered"})
    for role in roles:
        assert stream(role) == wanted[role], (role, stream(role), wanted[role])
        receipts = jsonl(lab.root / f"receipts-{role}.jsonl")
        assert receipts and all(str(r["target"]).startswith("kernel.") and
                                not str(r["message_id"]).startswith("sys_") for r in receipts), receipts
    assert jsonl(lab.root / "same-name-executions.jsonl") == execution_records
    return {"stream_types": 4, "early_and_late_callbacks": True, "off_phase_delivery": 0,
            "independent_toggle_controls": witnessed,
            "ordinary_business_executions": len(ids), "each_business_call_has_four_stages": True}
