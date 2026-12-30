"""Public CLI control list during an SDK-initiated rolling update."""
import json
from pathlib import Path
import subprocess
import sys
import time
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE={
    "id":"rolling_control_state_lookup","title":"Control list while SDK rolling candidate is gate-held",
    "families":["K10"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/update_control_state_probe.py","domains/python/rolling_contract_probe.py",
               "oracles/ledger.py","scenarios/common.py","scenarios/cases/rolling_generation_contracts.py",
               "scenarios/cases/candidate_startup_rejections.py"],
}

def run(lab):
    assert lab.ctl("attach","--spec",spec(lab,"old"))[0]==0
    lab.names.add("worker")
    def route():
        rc,r=lab.ctl("handlers","--target","worker.work","--view","full","--json")
        assert rc==0 and r["data"]["count"]==1,r
        return r["data"]["handlers"][0]
    wait_for(lambda:lab.ctl("handlers","--target","worker.work","--json")[1]["data"]["count"]==1,"old ready")
    manager=lab.root/"manager.json"
    lab.save(manager,{"domain_id":"manager","command":sys.executable,"working_dir":str(lab.root),
                     "args":[str(Path(__file__).resolve().parents[2]/"domains/python/update_control_state_probe.py")],
                     "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(manager))[0]==0
    lab.names.add("manager")
    wait_for(lambda:lab.ctl("handlers","--target","manager.update","--json")[1]["data"]["count"]==1,"manager ready")
    def state():
        rc,r=lab.cli("control","list","--pipe",lab.pipe,timeout=4)
        assert rc==0 and r["ok"],r
        worker,=[d for d in r["data"]["domains"] if d["domain_id"]=="worker"]
        assert worker["status"]=="active" and isinstance(worker["pid"],int),r
        return worker
    old=state();old_route=route()
    assert has_running_pid(old["pid"])
    def call(gen,label):
        k="legacy" if gen=="old" else "current"
        r=require(lab.call("worker.work","Work",{k:label}),"completed")
        assert r["data"]=={gen+"_result":label}
        return r
    before=call("old","before")
    spec(lab,"new")
    gate=lab.root/"candidate-ready"
    proc=subprocess.Popen([str(lab.args.kernel),*lab.call_args("manager.update","Update",{})],
                          cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        wait_for((lab.root/"candidate-at-start").exists,"candidate held before Ready",6)
        assert proc.poll() is None and not gate.exists()
        start=time.monotonic_ns()
        samples=[state(),state()]
        held_route=route()
        finish=time.monotonic_ns()
        assert samples==[old,old] and held_route==old_route and has_running_pid(old["pid"]),samples
        assert proc.poll() is None and not gate.exists()
        lab.save(lab.root/"during-control-witness.json",{"before":old,"samples":samples,"started_ns":start,
                 "finished_ns":finish,"candidate_entered":True,"ready_gate":False,"update_pending":True,"route":held_route})
        mid=call("old","during-control")
        assert not gate.exists() and proc.poll() is None
        gate.touch(exist_ok=False)
        out,err=proc.communicate(timeout=10)
        assert proc.returncode==0,(out,err)
        result=require((proc.returncode,json.loads(out)),"completed")
        assert result["data"]["status"]=="completed",result
        new=state();new_route=route()
        assert new["pid"]!=old["pid"] and new_route["instance_id"]!=old_route["instance_id"] and has_running_pid(new["pid"])
        assert result["data"]["result"]["instance_id"]==new_route["instance_id"]
        after=call("new","after")
        assert jsonl(lab.root/"old-entered.jsonl")==jsonl(lab.root/"old-effect.jsonl")==[
            {"id":before["message_id"],"generation":"old","input":"before"},{"id":mid["message_id"],"generation":"old","input":"during-control"}]
        assert jsonl(lab.root/"new-entered.jsonl")==jsonl(lab.root/"new-effect.jsonl")==[{"id":after["message_id"],"generation":"new","input":"after"}]
        lab.save(lab.root/"control-state-witness.json",{"old":old,"new":new,"old_route":old_route,"new_route":new_route,
                 "before":before,"held":mid,"after":after,"update":result})
        return {"control_queries_during_gate":2,"old_pid":old["pid"],"new_pid":new["pid"],"business_controls":3}
    finally:
        gate.touch()
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=5)
