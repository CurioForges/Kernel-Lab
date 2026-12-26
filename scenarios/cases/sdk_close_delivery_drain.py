"""Observe persistent delivery queue ownership across a real SDK normal close."""
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE={"id":"sdk_close_delivery_drain","title":"SDK normal close preserves pending peer delivery and drains its durable queue",
      "families":["E06"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/shutdown_peer_probe.py","oracles/ledger.py",
                 "scenarios/cases/candidate_startup_rejections.py","scenarios/cases/source_disconnect.py",
                 "scenarios/common.py","scenarios/recovery_fixture.py"]}

def run(lab):
    script=Path(__file__).resolve().parents[2]/"domains/python/shutdown_peer_probe.py"
    pids={}
    for role,method in (("target","work"),("source","submit")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(script),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,out=lab.ctl("attach","--spec",str(spec));assert rc==0,out
        lab.names.add(role);pids[role]=out["data"]["pid"]
        eventually(lambda:route_count(lab,role+"."+method)==1,role+" ready")
    assert all(has_running_pid(pid) for pid in pids.values())
    def counts():
        return {k:query(lab.db,"SELECT count(*) FROM "+v)[0][0]
                for k,v in (("live","messages"),("outbox","kernel_outbox"))}
    baseline=counts();assert baseline=={"live":0,"outbox":0}
    prior=require(lab.call("target.work","Durable",{"kind":"control"}),"completed")
    assert counts()==baseline
    outer=require(lab.call("source.submit","Durable",{}),"completed")
    mid=outer["data"]["child_id"]
    def read(name):
        p=lab.root/name
        return eventually(lambda:p.is_file() and json.loads(p.read_bytes()),name)
    assert read("target-entered.json")=={"message_id":mid,"kind":"gated"}
    eventually(lambda:[r[0] for r in state(lab.db,mid)["live"]]==["started"],"actual peer Started")
    pending=state(lab.db,mid)
    assert not pending["audit"] and len(pending["outbox"])==1
    assert json.loads(pending["outbox"][0][1])["message_id"]==mid
    assert counts()=={"live":1,"outbox":1}
    assert has_running_pid(pids["source"]) and has_running_pid(pids["target"])
    assert jsonl(lab.root/"effects.jsonl")==[{"message_id":prior["message_id"],"kind":"control"}]
    (lab.root/"go-close").touch(exist_ok=False)
    close=read("normal-close.json")
    assert close["gate"] and not close["stats"]["transport_closed"]
    eventually(lambda:route_count(lab,"source.submit")==0 and not has_running_pid(pids["source"]),"normal source exit")
    lab.names.discard("source")
    closed=state(lab.db,mid)
    assert closed==pending and counts()=={"live":1,"outbox":1}
    assert has_running_pid(pids["target"]) and not (lab.root/"go-complete").exists()
    lab.save(lab.root/"close-queue-witness.json",{"baseline":baseline,"pids":pids,"prior":prior,"outer":outer,
             "pending":pending,"closed":closed,"close":close,"source_exited":True})
    (lab.root/"go-complete").touch(exist_ok=False)
    eventually(lambda:state(lab.db,mid)["audit"],"peer completes")
    drained=state(lab.db,mid)
    assert not drained["live"] and not drained["outbox"] and len(drained["audit"])==1
    assert drained["audit"][0][0]=="completed" and json.loads(drained["audit"][0][1])=={"kind":"gated","done":True}
    assert counts()==baseline
    controls=[require(lab.call("target.work","Durable",{"kind":"control"}),"completed") for _ in range(2)]
    assert counts()==baseline
    expected=[{"message_id":prior["message_id"],"kind":"control"},{"message_id":mid,"kind":"gated"},
              *[{"message_id":r["message_id"],"kind":"control"} for r in controls]]
    assert jsonl(lab.root/"effects.jsonl")==expected
    assert has_running_pid(pids["target"])
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert len(audit)==5 and {r[0] for r in audit}=={mid,outer["message_id"],prior["message_id"],*[r["message_id"] for r in controls]}
    assert all(r[2]=="completed" for r in audit)
    snap=snapshot(lab.db);assert snap["integrity"]==[("ok",)] and not snap["duplicate_terminal"] and snap["live"]==snap["outbox"]==0
    lab.save(lab.root/"drained-queue-witness.json",{"drained":drained,"counts":counts(),"controls":controls,"audit":audit,"effects":expected})
    return {"kernel_live_outbox_baseline":[0,0],"at_sdk_close":[1,1],"after_peer_completion":[0,0],"post_close_controls":2}
