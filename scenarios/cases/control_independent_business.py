"""A real occupied native control channel must not stop an independently connected SDK domain."""
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
import time
from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id":"control_independent_business","title":"Independent ordinary SDK business during occupied native control",
    "families":["K07"],"scope":"partial family sample","platforms":["windows","linux"],
    "sources":["controller/lab.py","domains/python/control_independent_business_probe.py",
               "domains/python/rolling_contract_probe.py","domains/python/probe.py","oracles/ledger.py",
               "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py",
               "scenarios/cases/candidate_startup_rejections.py"],
}

def run(lab):
    lab.attach("worker0")
    assert lab.ctl("attach","--spec",spec(lab,"old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda:lab.ctl("handlers","--target","worker.work","--json")[1].get("data",{}).get("count")==1,"old ready")
    driver = lab.root / "driver.json"
    lab.save(driver,{"domain_id":"driver","command":sys.executable,"working_dir":str(lab.root),
                     "args":[str(Path(__file__).resolve().parents[2]/"domains/python/control_independent_business_probe.py")],
                     "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(driver))[0]==0
    lab.names.add("driver")
    wait_for(lambda:lab.ctl("handlers","--target","driver.exercise","--json")[1].get("data",{}).get("count")==1,"driver ready")
    rc, listing=lab.ctl("list")
    assert rc==0
    old=next(d for d in listing["data"]["domains"] if d["domain_id"]=="worker")
    independent=next(d for d in listing["data"]["domains"] if d["domain_id"]=="worker0")
    before=require(lab.echo("before-control"),"completed")
    gate=lab.root/"candidate-ready"

    def spawn(stack,label,args):
        out=stack.enter_context((lab.root/(label+".json")).open("wb"))
        err=stack.enter_context((lab.root/(label+".stderr")).open("wb"))
        p=subprocess.Popen([str(lab.args.kernel),*args],cwd=lab.root,env=lab.env,stdout=out,stderr=err,
                           creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        def reap():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
        stack.callback(reap)
        return p

    with ExitStack() as stack:
        outer=spawn(stack,"outer",lab.call_args("driver.exercise","Exercise",{}))
        wait_for((lab.root/"driver-armed").exists,"ordinary SDK driver armed")
        control=spawn(stack,"control-update",["control","update","worker","--spec",spec(lab,"new"),"--pipe",lab.pipe])
        try:
            wait_for((lab.root/"candidate-at-start").exists,"candidate gate")
            assert control.poll() is None and outer.poll() is None and not gate.exists()
            assert has_running_pid(old["pid"]) and has_running_pid(independent["pid"])
            t0=time.monotonic_ns()
            (lab.root/"driver-go").touch(exist_ok=False)
            wait_for((lab.root/"driver-result.json").exists,"independent SDK receipt during occupied control",7)
            evidence=json.loads((lab.root/"driver-result.json").read_bytes())
            t1=time.monotonic_ns()
            assert control.poll() is None and not gate.exists()
            assert has_running_pid(old["pid"]) and has_running_pid(independent["pid"])
            assert t0<=evidence["began_ns"]<=evidence["ended_ns"]<=t1
            value={"id":"during-control","role":"worker0","generation":"old"}
            receipt=evidence["receipt"]
            assert receipt["status"]=="completed" and receipt["data"]==value,receipt
            row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(receipt["message_id"],))
            assert row[:2]==("worker0.echo","completed") and json.loads(row[2])==value
            lab.save(lab.root/"control-business-overlap.json",{"control_pending":True,"gate_present":False,"old":old,
                     "independent":independent,"t0":t0,"t1":t1,"evidence":evidence})
        finally:
            gate.touch()
        assert control.wait(timeout=10)==0
        assert outer.wait(timeout=10)==0
    update=json.loads((lab.root/"control-update.json").read_bytes())
    result=json.loads((lab.root/"outer.json").read_bytes())
    assert update["ok"] and update["data"]["old_pid"]==old["pid"] and update["data"]["new_pid"]!=old["pid"]
    assert result["status"]=="completed" and result["data"]==receipt
    rc,listing=lab.ctl("list")
    assert rc==0
    assert next(d for d in listing["data"]["domains"] if d["domain_id"]=="worker0")["pid"]==independent["pid"]
    after=require(lab.echo("after-control"),"completed")
    ids=[before["message_id"],receipt["message_id"],after["message_id"]]
    assert [e["message_id"] for e in executions(lab.root)]==ids
    assert len(set(ids))==3
    rows=query(lab.db,"SELECT message_id,target,status,data FROM audit")
    assert len(rows)==4
    for mid,label in zip(ids,("before-control","during-control","after-control")):
        found,=[x for x in rows if x[0]==mid]
        assert found[1:3]==("worker0.echo","completed") and json.loads(found[3])=={"id":label,"role":"worker0","generation":"old"}
    s=snapshot(lab.db)
    assert s["live"]==s["outbox"]==0
    lab.save(lab.root/"control-business-final.json",{"ids":ids,"outer":result,"update":update})
    return {"independent_business_ids":ids,"completed_during_control":True}
