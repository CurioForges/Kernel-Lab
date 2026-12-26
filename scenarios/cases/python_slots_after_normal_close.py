"""The normal public SDK shutdown reclaims its locally owned slots after reader closure."""
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE={"id":"python_slots_after_normal_close", "title":"Public SDK local slots after normal close",
      "families":["L03"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/slots_after_close_probe.py","oracles/ledger.py",
                 "scenarios/cases/candidate_startup_rejections.py","scenarios/cases/rolling_generation_contracts.py",
                 "scenarios/common.py"]}

def run(lab):
    fixture=Path(__file__).resolve().parents[2]/"domains/python/slots_after_close_probe.py"
    pids={}
    for role,method in (("target","work"),("source","prepare")):
        p=lab.root/(role+".json")
        lab.save(p,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                    "args":[str(fixture),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,r=lab.ctl("attach","--spec",str(p));assert rc==0,r
        lab.names.add(role);pids[role]=r["data"]["pid"]
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+method,"--json")[1].get("data",{}).get("count")==1,
                 role+" ready")
    outer=require(lab.call("source.prepare","Prepare",{}),"completed")
    ids=outer["data"]
    def read(name):
        p=lab.root/name
        return wait_for(lambda:p.exists() and json.loads(p.read_bytes()),name)
    before=read("slots-before-close.json")
    assert before["completed"]==ids["completed"] and before["held"]==ids["held"]
    assert before["during"]["results"]==2 and not before["during"]["transport_closed"]
    assert query(lab.db,"SELECT status FROM audit WHERE message_id=?",(ids["completed"],))==[("completed",)]
    assert query(lab.db,"SELECT status FROM messages WHERE message_id=?",(ids["held"],))==[("started",)]
    assert query(lab.db,"SELECT count(*) FROM kernel_outbox WHERE delivery_id=?",(ids["held"],))==[(1,)]
    assert has_running_pid(pids["source"]) and has_running_pid(pids["target"])
    (lab.root/"request-close").touch(exist_ok=False)
    at_close=read("on-close-stats.json")
    # Release one already-admitted business operation; never inject a transport frame.
    (lab.root/"release-held").touch(exist_ok=False)
    after=read("after-close-stats.json")
    assert after["transport_closed"] and after["results"]==after["pending"]==after["orphans"]==0
    wait_for(lambda:not has_running_pid(pids["source"]),"source process exited")
    lab.names.discard("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.prepare","--json")[1].get("data",{}).get("count")==0,
             "old source route gone")
    assert has_running_pid(pids["target"])
    assert query(lab.db,"SELECT status FROM audit WHERE message_id=?",(ids["held"],))==[("completed",)]
    assert jsonl(lab.root/"effects.jsonl")==[{"id":ids["completed"],"kind":"first"},{"id":ids["held"],"kind":"held"}]
    snap=snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert len(audit)==3 and {r[0] for r in audit}=={ids["held"],ids["completed"],outer["message_id"]}
    assert all(r[2]=="completed" for r in audit)
    lab.save(lab.root/"slots-close-witness.json",{"pids":pids,"outer":outer,"before":before,
            "on_close":at_close,"after":after,"audit":audit,"snapshot":snap})
    return {"slots_before":before["before"]["results"],"owned_slots":before["during"]["results"],
            "slots_after":after["results"],"transport_closed":after["transport_closed"],"peer_completed":2}
