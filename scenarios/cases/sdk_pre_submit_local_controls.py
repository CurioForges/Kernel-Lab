"""Independent target and ledger evidence for pre-submit caller scheduling controls."""
import json
import sys
from pathlib import Path
from oracles.ledger import executions,query,snapshot
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE={"id":"sdk_pre_submit_local_controls","title":"Caller timeout and cancellation before SDK submission",
      "families":["L02"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/probe.py","domains/python/pre_submit_local_controls_probe.py",
                 "oracles/ledger.py","scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py"]}

def run(lab):
    lab.attach("worker0")
    script=Path(__file__).resolve().parents[2]/"domains/python/pre_submit_local_controls_probe.py"
    spec=lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(script)],"auto_restart":False,"env":{"PYTHONPATH":str(lab.sdk)}})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.drive","--json")[1].get("data",{}).get("count")==1,"source ready")
    outer=require(lab.call("source.drive","Drive",{}),"completed")
    v=outer["data"]
    assert v["timeout"] and v["cancel"] and v["slots_before"]==v["slots_after"]=={"pending":0,"results":0,"orphans":0}
    t=v["control"]; mid=t["message_id"]
    assert t["status"]=="completed" and t["data"]=={"id":"actual-control","role":"worker0","generation":"old"}
    assert v["writes"]==[{"seq":t["seq"],"label":"actual-control"}]
    assert [r["status"] for r in v["receipts"]]==["sent","received","started","completed"]
    assert all(r["message_id"]==mid and r["logical_id"]==t["logical_id"] and r["seq"]==t["seq"] for r in v["receipts"])
    expected=[dict(t["data"],message_id=mid,mode="echo")]
    assert executions(lab.root)==expected
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit")
    assert len(audit)==2 and {r[0] for r in audit}=={mid,outer["message_id"]}
    assert next((target,status,json.loads(data)) for ident,target,status,data in audit if ident==mid)==("worker0.echo","completed",t["data"])
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0 and not final["duplicate_terminal"]
    lab.save(lab.root/"pre-submit-proof.json",{"outer":outer,"executions":expected,"snapshot":final})
    return {"caller_timeout_before_initial_step":True,"caller_cancel_before_initial_step":True,"actual_target_writes":1,"target_executions":1}
