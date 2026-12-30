"""Separate receipt dispatch markers, application entry, service and completion clocks."""
import json
import subprocess
import sys
import time
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.recovery_fixture import state

CASE={"id":"dispatch_latency_markers","title":"Ordinary dispatch timing separate from handler service time",
      "families":["E07"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/handler_timing_probe.py","domains/python/dispatch_clock_probe.py",
                 "oracles/ledger.py","scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py","scenarios/recovery_fixture.py"]}

def run(lab):
    for role,handler,script in (("timed","work","handler_timing_probe.py"),("dispatchclock","drive","dispatch_clock_probe.py")):
        spec=lab.root/(role+".json")
        fixture=Path(__file__).resolve().parents[2]/"domains/python"/script
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                  "args":[str(fixture),str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        assert lab.ctl("attach","--spec",str(spec))[0]==0
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1].get("data",{}).get("count"),role)
    baseline=require(lab.call("dispatchclock.drive","Drive",{"label":"baseline","held":False}),"completed")
    gate=lab.root/"release-timed"
    raw=lab.root/"held-outer.json"
    with raw.open("wb") as out,(lab.root/"held-stderr.txt").open("wb") as err:
        proc=subprocess.Popen([str(lab.args.kernel),*lab.call_args("dispatchclock.drive","Drive",{"label":"held","held":True})],
                              cwd=lab.root,env=lab.env,stdout=out,stderr=err)
        try:
            entry=wait_for(lambda:next((x for x in jsonl(lab.root/"handler-timing.jsonl") if x["label"]=="held" and x["stage"]=="entry"),None),
                           "actual held handler entry",5)
            def started():
                live=state(lab.db,entry["message_id"])
                return live if [x[0] for x in live["live"]]==["started"] and len(live["outbox"])==1 and not live["audit"] else None
            pending=wait_for(started,"durable Started",4)
            assert not gate.exists() and proc.poll() is None
            hold_start=time.monotonic_ns()
            time.sleep(.2)
            hold_end=time.monotonic_ns()
            assert started()==pending and not gate.exists() and proc.poll() is None
            assert not any(x["label"]=="held" and x["stage"]=="return" for x in jsonl(lab.root/"handler-timing.jsonl"))
            gate.touch(exist_ok=False)
            assert proc.wait(timeout=6)==0
        finally:
            if not gate.exists():gate.touch()
            if proc.poll() is None:
                proc.kill();proc.wait(timeout=5)
    held=json.loads(raw.read_bytes())
    assert held["status"]=="completed"
    outers=[baseline,held]
    observations=jsonl(lab.root/"dispatch-source.jsonl")
    assert observations==[x["data"] for x in outers]
    target=jsonl(lab.root/"handler-timing.jsonl")
    measurements=[]
    for outer,record in zip(outers,observations):
        reply=record["result"];mid=reply["message_id"];label=record["request"]["label"]
        assert record["outer_id"]==outer["message_id"]
        assert (reply["target"],reply["status"],reply["policy"],reply["data"])==("timed.work","completed","durable",{"label":label})
        e,r=[x for x in target if x["message_id"]==mid]
        assert (e["stage"],r["stage"],e["label"],r["label"])==("entry","return",label,label)
        assert record["submit_ns"]<=e["monotonic_ns"]<=r["monotonic_ns"]<=record["done_ns"]
        obs=record["observations"];receipts=[x["receipt"] for x in obs]
        assert [x["status"] for x in receipts]==["sent","received","started","completed"]
        assert all(x["message_id"]==mid and x["logical_id"]==reply["logical_id"] and x["target"]=="timed.work" for x in receipts)
        assert receipts[-1]==reply
        ticks=[x["timestamp"] for x in receipts]
        assert ticks==sorted(ticks)
        seen=[x["observed_ns"] for x in obs]
        assert seen==sorted(seen) and record["submit_ns"]<=seen[0]<=seen[-1]<=record["done_ns"]
        measurements.append({"label":label,"message_id":mid,"receipt_sent_to_started_ms":ticks[2]-ticks[0],
             "submit_to_entry_ns":e["monotonic_ns"]-record["submit_ns"],
             "handler_service_ns":r["monotonic_ns"]-e["monotonic_ns"],"request_total_ns":record["done_ns"]-record["submit_ns"]})
    assert hold_end-hold_start>=200_000_000 and measurements[1]["handler_service_ns"]>=hold_end-hold_start
    assert len(target)==4 and len({x["message_id"] for x in measurements})==2
    allr=[baseline["data"]["result"],baseline,held["data"]["result"],held]
    audit=query(lab.db,"select message_id,target,status,data from audit order by id")
    assert [(a,b,c,json.loads(d)) for a,b,c,d in audit]==[(x["message_id"],x["target"],x["status"],x["data"]) for x in allr]
    snap=snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0 and not snap["duplicate_terminal"]
    lab.save(lab.root/"dispatch-timing-witness.json",{"outer":outers,"measurements":measurements,"hold_start_ns":hold_start,
              "hold_end_ns":hold_end,"pending":pending,"audit":audit})
    return {"samples":2,"separate_dispatch_service_total":True,"receipt_markers":8,"sla_claimed":False}

