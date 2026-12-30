"""Compare fixed-seed subscription schedules with paired independent stream logs."""
from collections import Counter
from pathlib import Path
import random
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.system_stream_subscription_lifecycle import KINDS, wait_for
from scenarios.common import require

CASE = {
    "id": "seeded_subscription_schedule",
    "title": "Seeded stream subscribe and unsubscribe operations match independent publisher evidence",
    "families": ["M06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/system_subscription_probe.py", "oracles/ledger.py",
                "scenarios/cases/system_stream_subscription_lifecycle.py", "scenarios/common.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/system_subscription_probe.py"
    for role, handler in (("early", "toggle"), ("late", "toggle"), ("worker", "probe"), ("publisher", "fire")):
        spec = lab.root / f"{role}.json"
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")
    roles = ("early", "late")
    wait_for(lambda: all((lab.root / f"subscribed-{role}").is_file() for role in roles), "callbacks ready")
    streams = ("logs", "notify", "telemetry", "observer")
    schedules = []
    for seed in (209, 3001):
        rng = random.Random(seed)
        order = list(streams)
        rng.shuffle(order)
        steps = [{"operation": "toggle", "stream": stream, "enabled": False} for stream in order[:2]]
        steps.append({"operation": "emit"})
        for stream in order[:2][::-1]:
            steps.extend([{"operation": "toggle", "stream": stream, "enabled": True}, {"operation": "emit"}])
        schedules.append({"seed": seed, "steps": [{"operation": "emit"}, *steps]})
    lab.save(lab.root / "subscription-schedules.json", {"source": "CLI", "fixed_control": "late",
             "mutable_client": "early", "fixture": "domains/python/system_subscription_probe.py",
             "schedules": schedules})

    def seen(role):
        try:
            return Counter((row["stream"], row["label"]) for row in jsonl(lab.root / f"streams-{role}.jsonl"))
        except ValueError:
            return Counter()

    expected = {role: Counter() for role in roles}
    active = set(streams)
    executions = []
    emit_checkpoints = 0
    for schedule in schedules:
        for step, action in enumerate(schedule["steps"]):
            if action["operation"] == "toggle":
                stream, enabled = action["stream"], action["enabled"]
                row = require(lab.call("early.toggle", "Toggle", {"stream": stream, "enabled": enabled}),
                              "completed")["data"]
                assert [x["status"] for x in row["receipts"]] == ["subscribed" if enabled else "unsubscribed"]
                (active.add if enabled else active.remove)(stream)
                continue
            label = f"seed{schedule['seed']}-step{step}"
            result = require(lab.call("publisher.fire", "Fire", {"label": label}), "completed")["data"]
            for kind, row in zip(KINDS, result["business"], strict=True):
                mid = row["id"]
                marker = f"lab-four-streams-{label}-{kind}"
                assert row["data"] == {"kind": kind, "marker": marker}
                assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,)) == [("completed",)]
                executions.append({"id": mid, "type": kind, "marker": marker})
            emitted = Counter({("logs", label): 2, ("notify", label): 1, ("telemetry", label): 1,
                               **{("observer", label + "-" + kind): 1 for kind in KINDS}})
            expected["late"].update(emitted)
            expected["early"].update({key: n for key, n in emitted.items() if key[0] in active})
            for role in roles:
                wait_for(lambda: sum(seen(role).values()) >= sum(expected[role].values()), role + "/" + label)
                assert seen(role) == expected[role], (role, label)
            emit_checkpoints += 1
        assert active == set(streams)
    assert all(seen(role) == expected[role] for role in roles)
    assert jsonl(lab.root / "same-name-executions.jsonl") == executions
    assert len({row["id"] for row in executions}) == len(executions)
    return {"schedules": schedules, "emit_checkpoints": emit_checkpoints,
            "peer_callback_counts": {role: sum(expected[role].values()) for role in roles},
            "publisher_business_calls_verified": len(executions),
            "all_subscriptions_restored": True}
