"""Controlled candidate exit after a real private registration, before Ready/cutover."""
import json,subprocess,sys
from contextlib import ExitStack
from pathlib import Path
from oracles.ledger import executions,query,snapshot
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE={"id":"rolling_registered_candidate_exit","title":"Registered rolling candidate exits before Ready without replacing old route","families":["J04"],"scope":"partial family sample","platforms":["windows","linux"],"sources":["controller/lab.py","domains/python/probe.py","domains/python/candidate_registered_exit_probe.py","domains/python/discovery_client.py","oracles/ledger.py","scenarios/common.py","scenarios/cases/rolling_generation_contracts.py","scenarios/cases/candidate_startup_rejections.py"]}

def run(lab):
    lab.attach("worker0","old")
    fixtures=Path(__file__).resolve().parents[2]/"domains/python"
    def attach_observer():
        p=lab.root/"observer.json";lab.save(p,{"domain_id":"observer","command":sys.executable,"working_dir":str(lab.root),"args":[str(fixtures/"discovery_client.py"),"observer"],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        assert lab.ctl("attach","--spec",str(p))[0]==0;lab.names.add("observer")
        wait_for(lambda:lab.ctl("handlers","--target","observer.inspect","--json")[1].get("data",{}).get("count"),"observer ready")
    attach_observer()
    def catalog():
        r=require(lab.call("observer.inspect","Inspect",{"domain":"worker0","view":"full","scope":"business","include_inactive":True}),"completed")
        assert r["data"]["status"]=="completed";return r["data"]["data"]
    baseline=catalog();old=next(x["instance_id"] for x in baseline["handlers"] if x["target"]=="worker0.echo");assert "worker0.candidate_only" not in baseline["routes"]
    seen=[]
    def echo(label):
        r=require(lab.echo(label),"completed");assert r["data"]=={"id":label,"role":"worker0","generation":"old"}
        seen.append((label,r["message_id"]));return r
    before=echo("registered-exit-before")
    spec=lab.root/"candidate.json";lab.save(spec,{"domain_id":"worker0","command":sys.executable,"working_dir":str(lab.root),"args":[str(fixtures/"candidate_registered_exit_probe.py")],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    with ExitStack() as s:
        out=s.enter_context((lab.root/"update.json").open("wb"));err=s.enter_context((lab.root/"update.stderr").open("wb"))
        cmd=[str(lab.args.kernel),"control","update","worker0","--spec",str(spec),"--pipe",lab.pipe]
        client=subprocess.Popen(cmd,cwd=lab.root,env=lab.env,stdout=out,stderr=err,**({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
        def stop():
            if client.poll() is None:client.kill();client.wait(timeout=5)
        s.callback(stop)
        marker=lab.root/"registered-before-ready.json"
        ready=wait_for(lambda:marker.is_file() and json.loads(marker.read_bytes()),"candidate registered but Ready gated",seconds=4)
        assert ready["managed_ready"] and client.poll() is None and has_running_pid(ready["pid"])
        receipt,=[r for r in ready["receipts"] if r["status"]=="completed"]
        assert receipt["target"]=="kernel.registry" and receipt["message_type"]=="RegisterHandlers" and receipt["message_id"]
        held=catalog();assert held==baseline
        mid=echo("registered-exit-held")
        assert client.poll() is None and has_running_pid(ready["pid"]) and not (lab.root/"candidate-effect").exists()
        lab.save(lab.root/"pending-witness.json",{"registered":ready,"old_instance":old,"catalog":held,"old_call":mid,"update_pending":True})
        (lab.root/"exit-before-ready").touch(exist_ok=False)
        rc=client.wait(timeout=8)
    denied=json.loads((lab.root/"update.json").read_bytes());assert rc!=0 and denied["error"]=="update_failed",denied
    cut=json.loads((lab.root/"about-to-exit.json").read_bytes());assert cut=={"pid":ready["pid"],"code":37,"returned_on_start":False}
    wait_for(lambda:not has_running_pid(ready["pid"]),"candidate exited")
    assert not (lab.root/"candidate-effect").exists() and catalog()==baseline
    after=echo("registered-exit-after")
    assert [(x["id"],x["message_id"]) for x in executions(lab.root)]==seen
    audits=query(lab.db,"SELECT message_id,target,status,data FROM audit WHERE target='worker0.echo'")
    assert len(audits)==3 and {x[0] for x in audits}=={x[1] for x in seen} and all(x[2]=="completed" for x in audits)
    final=snapshot(lab.db);assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    lab.save(lab.root/"final-witness.json",{"old_instance":old,"candidate_pid":ready["pid"],"registered_id":receipt["message_id"],"update_exit":rc,"failure":denied,"old_calls":seen,"audits":audits,"final":final})
    return {"candidate_registered":True,"candidate_exited_before_ready":True,"old_calls":3,"candidate_exit":37}
