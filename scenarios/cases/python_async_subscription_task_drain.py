"""Measure real asyncio callback tasks after ordinary Notify unsubscribe and drain."""
from pathlib import Path
import sys
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.notify_telemetry_semantics import wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {"id": "python_async_subscription_task_drain",
        "title": "Async Notify callback tasks return to baseline after unsubscribe and drain",
        "families": ["L07"], "scope": "partial family sample",
        "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/async_subscription_task_probe.py",
                    "oracles/ledger.py", "scenarios/cases/notify_telemetry_semantics.py",
                    "scenarios/cases/candidate_startup_rejections.py", "scenarios/common.py"]}

def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/async_subscription_task_probe.py"
    root = lab.root
    pids = {}
    for role, handler in (("subject", "state"), ("peer", "state"), ("publisher", "fire")):
        spec = root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(root),
                        "args": [str(fixture), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and reply["ok"], reply
        lab.names.add(role)
        pids[role] = reply["data"]["pid"]
        wait_for(lambda:lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")
    assert len(set(pids.values())) == 3
    for role in ("subject", "peer"):
        wait_for((root / (role + "-subscribed")).is_file, role + " subscribed")

    replies = []
    def state(action="sample"):
        reply = require(lab.call("subject.state", "State", {"action": action}), "completed")
        replies.append(reply)
        data = reply["data"]
        assert data["pid"] == pids["subject"] and has_running_pid(pids["subject"])
        return data

    def fire(label):
        reply = require(lab.call("publisher.fire", "Fire", {"label": label}), "completed")
        replies.append(reply)
        assert reply["data"] == {"status": "delivered", "notification_type": "LabAsyncCleanup",
                                 "source": "publisher"}, reply

    def rows(role):
        path = root / (role + "-callbacks.jsonl")
        raw = path.read_bytes() if path.is_file() else b""
        return jsonl(path) if raw.endswith(b"\n") else []

    def record(role, stage, label):
        return {"stage": stage, "message": "lab-async-cleanup-" + label, "pid": pids[role]}

    def received(role, stage, label):
        return wait_for(lambda: record(role,stage,label) in rows(role), role + " " + stage + " " + label)

    fire("warm")
    received("subject", "finished", "warm")
    received("peer", "finished", "warm")
    baseline = state()
    assert baseline["task_ids"] == []
    rounds = []
    for i in range(1,4):
        held, off, resumed = f"held-{i}", f"off-{i}", f"resumed-{i}"
        fire(held)
        received("subject", "entered", held)
        received("peer", "finished", held)
        active = state()
        assert len(active["task_ids"]) == 1
        assert record("subject", "finished", held) not in rows("subject")
        cancelled = state("off")
        assert cancelled["reply"]["status"] == "unsubscribed"
        assert cancelled["task_ids"] == active["task_ids"]
        fire(off)
        received("peer", "finished", off)
        assert record("subject", "entered", off) not in rows("subject")
        assert state()["task_ids"] == active["task_ids"]
        (root / ("release-" + held)).touch(exist_ok=False)
        received("subject", "finished", held)
        def zero():
            value = state()
            return value if value["task_ids"] == [] else None
        drained = wait_for(zero, "callback task returns to zero")
        on = state("on")
        assert on["reply"]["status"] == "subscribed" and on["task_ids"] == []
        fire(resumed)
        received("subject", "finished", resumed)
        received("peer", "finished", resumed)
        final = wait_for(zero, "normal control task drained")
        rounds.append({"held":held,"off":off,"resumed":resumed,"active":active,
                       "unsubscribed":cancelled,"drained":drained,"resubscribed":on,"final":final})

    expected = ["warm"] + [f"{stage}-{i}" for i in range(1,4) for stage in ("held","off","resumed")]
    for role in ("subject","peer"):
        labels = [x for x in expected if role == "peer" or not x.startswith("off-")]
        assert rows(role) == [record(role, stage, label) for label in labels for stage in ("entered","finished")]
    ids = [r["message_id"] for r in replies]
    assert len(set(ids)) == len(ids)
    audit = query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert len(audit) == len(ids) and {r[0] for r in audit} == set(ids)
    assert all(r[2] == "completed" for r in audit)
    history = wait_for(lambda: (q if len(q:=query(lab.db,"SELECT message FROM hub_logs WHERE layer='NOTIFY' AND component='publisher' AND message LIKE 'lab-async-cleanup-%'"))==len(expected) else None), "committed notifications")
    assert sorted(history) == sorted(("lab-async-cleanup-"+label,) for label in expected)
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
    lab.save(root / "subscription-task-drain.json", {"pids":pids,"baseline":baseline,"rounds":rounds,
            "replies":replies,"history":history,"subject":rows("subject"),"peer":rows("peer"),"audit":audit})
    return {"rounds":3,"baseline_tasks":0,"active_tasks":[1]*3,"after_drain_tasks":[0]*3,
            "subject_callbacks":7,"peer_callbacks":10,"durable_calls":len(replies)}
