"""Completed business remains authoritative under later local wait controls."""
import json
import sys
from pathlib import Path
from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE={"id":"sdk_terminal_local_controls","title":"Local timeout and cancellation controls after terminal receipt",
      "families":["L02"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/probe.py","domains/python/terminal_wait_probe.py",
                 "oracles/ledger.py","scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py"]}

def run(lab):
    lab.attach("worker0")
    script=Path(__file__).resolve().parents[2]/"domains/python/terminal_wait_probe.py"
    spec=lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(script)],"auto_restart":False,"env":{"PYTHONPATH":str(lab.sdk)}})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.drive","--json")[1].get("data",{}).get("count")==1,"source ready")
    outer=require(lab.call("source.drive","Drive",{}),"completed")
    rows=outer["data"]["results"]
    assert [r["action"] for r in rows]==["timeout","cancel"]
    expected=[]
    ids=[outer["message_id"]]
    for r in rows:
        label="terminal-"+r["action"]
        t=r["terminal"]; mid=t["message_id"]; ids.append(mid)
        assert r["value"]==t and t["status"]=="completed"
        assert t["data"]["id"]==label and t["data"]["role"]=="worker0"
        assert r["cancelled"]==(r["action"]=="cancel") and r["slots_before"]==r["slots_after"]==0
        assert [x["status"] for x in r["trace"]]==["sent","received","started","completed"]
        assert all(x["message_id"]==mid and x["logical_id"]==t["logical_id"] and x["seq"]==t["seq"] for x in r["trace"])
        row,=query(lab.db,"SELECT source_domain,target,status,data FROM audit WHERE message_id=?",(mid,))
        assert row[:3]==("source","worker0.echo","completed") and json.loads(row[3])==t["data"]
        expected.append({"id":label,"role":"worker0","generation":t["data"]["generation"],"message_id":mid,"mode":"echo"})
    assert len(set(ids))==3 and executions(lab.root)==expected
    assert {r[0] for r in query(lab.db,"SELECT message_id FROM audit")}==set(ids)
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0 and not final["duplicate_terminal"]
    lab.save(lab.root/"terminal-wait-proof.json",{"outer":outer,"executions":expected,"snapshot":final})
    return {"terminal_receipts":2,"zero_timeout_ready_result":True,"cancel_before_local_wait_step":True,"unique_target_executions":2}
