"""Normal unsaturated observer control with a small paced independent business stream."""
import json
import sys
import time
from pathlib import Path
from oracles.ledger import executions, jsonl, query, snapshot
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {"id": "observer_steady_business_control", "title": "Ordinary paced business with a draining observation subscriber",
        "families": ["E03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/steady_observer_probe.py",
                    "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"]}


def run(lab):
    for role in ("worker0", "worker1"):
        lab.attach(role)
    script = Path(__file__).resolve().parents[2] / "domains/python/steady_observer_probe.py"
    spec = lab.root / "steadyobserver.json"
    lab.save(spec, {"domain_id": "steadyobserver", "command": sys.executable,
                    "working_dir": str(lab.root), "args": [str(script)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("steadyobserver")
    wait_for((lab.root / "steady-subscribed").is_file, "ordinary subscriber established")
    baseline = query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert len(baseline) == 1 and baseline[0][1:3] == ("kernel.observer", "completed")
    assert json.loads(baseline[0][3]) == {"status": "subscribed", "target": "kernel.observer"}
    marks = []
    traces = lab.root / "steady-observations.jsonl"
    earliest = time.monotonic_ns()
    for i in range(6):
        # One normal request at a time, never pile up or pause the subscriber.
        delay = (earliest - time.monotonic_ns()) / 1e9
        if delay > 0:
            time.sleep(delay)
        role, label = "worker" + str(i % 2), "steady-" + str(i)
        submit = time.monotonic_ns()
        reply = require(lab.echo(label, target=role + ".echo"), "completed")
        finish = time.monotonic_ns()
        assert reply["data"]["id"] == label and reply["data"]["role"] == role
        mid = reply["message_id"]
        def drained():
            try:
                rows = [r for r in jsonl(traces) if r["event"]["message_id"] == mid]
            except ValueError:
                return None
            return rows if len(rows) >= 4 else None
        seen = wait_for(drained, label + " four live observations")
        assert [r["event"]["status"] for r in seen] == ["sent", "received", "started", "completed"]
        assert all(r["event"]["target"] == role + ".echo" and r["event"]["logical_id"] == reply["logical_id"] for r in seen)
        assert all(r["event"]["stats"]["dropped_total"] == 0 for r in seen)
        assert seen[-1]["event"]["details"] == reply["data"]
        assert seen[-1]["event"]["stats"]["kernel_instance"]
        observed = time.monotonic_ns()
        assert submit <= seen[0]["received_ns"] <= seen[-1]["received_ns"] <= observed
        marks.append({"label": label, "reply": reply, "submit_ns": submit, "finish_ns": finish, "drained_ns": observed})
        earliest = max(submit + 200_000_000, observed)
    all_events = jsonl(traces)
    assert len(all_events) == 24 and len({r["event"]["event_id"] for r in all_events}) == 24
    assert [r["event"]["message_id"] for r in all_events] == [m["reply"]["message_id"] for m in marks for _ in range(4)]
    assert len({r["event"]["stats"]["kernel_instance"] for r in all_events}) == 1
    assert all(a["drained_ns"] <= b["submit_ns"] and b["submit_ns"] - a["submit_ns"] >= 200_000_000
               for a,b in zip(marks, marks[1:]))
    assert {r["id"]: r["message_id"] for r in executions(lab.root)} == {m["label"]:m["reply"]["message_id"] for m in marks}
    assert len(executions(lab.root)) == 6
    audit = query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert audit[:1] == baseline
    assert [(a,b,c,json.loads(d)) for a,b,c,d in audit[1:]] == [(m["reply"]["message_id"],m["reply"]["target"],"completed",m["reply"]["data"]) for m in marks]
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0 and not snap["duplicate_terminal"]
    lab.save(lab.root / "steady-witness.json", {"marks": marks, "baseline": baseline, "audit": audit})
    return {"business_calls": 6, "observations": 24, "dropped_total": 0, "pace_min_ms": 200,
            "queue_saturation_induced": False, "queue_capacity_measured": False}
