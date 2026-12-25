"""One ordinary gated durable handler must not stall an independent domain."""
import json
import subprocess
import time
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import attach, wait_for
from scenarios.recovery_fixture import state
from scenarios.common import require

CASE = {"id": "durable_gated_independent_probe", "title": "Independent ordinary call while a durable handler is gated",
        "families": ["E01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/delivery_policy_probe.py", "domains/python/probe.py",
                    "oracles/ledger.py", "scenarios/cases/delivery_policy_trajectories.py",
                    "scenarios/recovery_fixture.py", "scenarios/common.py"]}

def run(lab):
    attach(lab, "target", "work")
    lab.attach("worker0")
    before = require(lab.call("worker0.echo", "Echo", {"id":"before-gate", "mode":"echo"}), "completed")
    data = {"id":"held-durable", "outcome":"success"}
    gate = lab.root / "release-held-durable"
    cmd = lab.call_args("target.work", "Durable", data)
    with (lab.root / "held-raw.json").open("wb") as out, (lab.root / "held-stderr.txt").open("wb") as err:
        proc = subprocess.Popen([str(lab.args.kernel), *cmd], cwd=lab.root, env=lab.env, stdout=out, stderr=err)
        try:
            rows = wait_for(lambda: jsonl(lab.root / "entries.jsonl"), "ordinary target entered gate", 6)
            entry, = rows
            mid = entry["id"]
            assert entry == {"case":data["id"], "id":mid, "kind":"Durable"}
            def held():
                s = state(lab.db, mid)
                if [r[0] for r in s["live"]] != ["started"] or len(s["outbox"]) != 1:
                    return None
                assert not s["audit"] and not gate.exists() and proc.poll() is None
                assert jsonl(lab.root / "effects.jsonl") == []
                return s
            first = wait_for(held, "durable Started while target blocked", 4)
            t0 = time.monotonic_ns()
            probe = require(lab.cli(*lab.call_args("worker0.echo", "Echo", {"id":"during-gate", "mode":"echo"}), timeout=5), "completed")
            t1 = time.monotonic_ns()
            second = held()
            assert second == first and t1 > t0
            assert probe["data"] == {"id":"during-gate", "role":"worker0", "generation":"old"}
            assert [(a,b,json.loads(c)) for a,b,c in query(lab.db, "select target,status,data from audit where message_id=?", (probe["message_id"],))] == [
                ("worker0.echo","completed",probe["data"])]
            lab.save(lab.root / "gated-witness.json", {"entry":entry,"before":before,"probe":probe,
                      "before_state":first,"after_state":second,"probe_start_ns":t0,"probe_end_ns":t1,
                      "gate_open":gate.exists(),"caller_active":proc.poll() is None,"effects":jsonl(lab.root/"effects.jsonl")})
            gate.touch(exist_ok=False)
            assert proc.wait(timeout=8)==0
        finally:
            if not gate.exists():
                gate.touch()
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
    result = json.loads((lab.root/"held-raw.json").read_bytes())
    assert (result["message_id"],result["status"],result["data"]) == (mid,"completed",{"marker":data["id"]})
    assert jsonl(lab.root/"entries.jsonl") == jsonl(lab.root/"effects.jsonl") == [entry]
    after = require(lab.call("worker0.echo","Echo",{"id":"after-gate","mode":"echo"}),"completed")
    all_receipts=[before,probe,result,after]
    assert len({r["message_id"] for r in all_receipts})==4
    audit=query(lab.db,"select message_id,target,status,data from audit order by id")
    assert [(a,b,c,json.loads(d)) for a,b,c,d in audit]==[(r["message_id"],r["target"],r["status"],r["data"]) for r in all_receipts]
    assert [x["message_id"] for x in jsonl(lab.root/"worker0-executions.jsonl")]==[r["message_id"] for r in (before,probe,after)]
    snap=snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0 and not snap["duplicate_terminal"]
    lab.save(lab.root/"terminal-witness.json",{"held":result,"after":after,"audit":audit,"ledger":snap})
    return {"independent_completed_while_held":True,"held_completed_once":True,"ordinary_calls":4,"pressure_measured":False}

