"""Confirm endpoint retirement with a real Started obligation and target self-exit."""
import json
from pathlib import Path
import subprocess
import sys
from oracles.ledger import query, snapshot
from oracles.target_exit import check_target_exit
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.sdk_restart_endpoint_retirement import retired
from scenarios.common import require

CASE={"id":"domain_fault_endpoint_retirement","title":"Faulted target's Started delivery and both owned endpoints resolve","families":["J09"],"scope":"partial family sample","platforms":["windows","linux"],"sources":["controller/lab.py","domains/python/fault_endpoint_probe.py","domains/python/probe.py","oracles/ledger.py","oracles/target_exit.py","scenarios/cases/candidate_startup_rejections.py","scenarios/cases/rolling_generation_contracts.py","scenarios/cases/sdk_restart_endpoint_retirement.py","scenarios/common.py"]}

def run(lab):
    lab.attach("worker0")
    role="exitworker"; target=role+".work"; marker=lab.root/"endpoint-private.json"
    path=lab.root/"exitworker.json"; fixture=Path(__file__).resolve().parents[2]/"domains/python/fault_endpoint_probe.py"
    lab.save(path,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),"args":[str(fixture),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,r=lab.ctl("attach","--spec",str(path));assert rc==0,r
    lab.names.add(role);pid=r["data"]["pid"]
    def route():
        rc,v=lab.ctl("handlers","--target",target,"--json");assert rc==0,v
        return v["data"]["handlers"]
    try:
        row,=wait_for(route,"fixture ready"); assert has_running_pid(pid)
        assigned=json.loads(marker.read_bytes());assert len(set(assigned))==2 and all(not retired(p) for p in assigned)
        p=subprocess.Popen([str(lab.args.kernel),*lab.call_args(target,"Work",{})],cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            entry=wait_for(lambda: json.loads((lab.root/"entry.json").read_bytes()) if (lab.root/"entry.json").exists() else None,"real business entry")
            mid=entry["message_id"]; assert entry["pid"]==pid
            def live():return query(lab.db,"SELECT status FROM messages WHERE message_id=?",(mid,))
            def pending():return query(lab.db,"SELECT count(*) FROM kernel_outbox WHERE delivery_id=?",(mid,))[0][0]
            def audit():return query(lab.db,"SELECT status,data FROM audit WHERE message_id=?",(mid,))
            wait_for(lambda:live()==[("started",)] and pending()==1,"Started and pending")
            assert not audit() and p.poll() is None and has_running_pid(pid) and all(not retired(x) for x in assigned)
            lab.save(lab.root/"before-endpoint-exit.json",{"pid":pid,"instance":row["instance_id"],"message_id":mid,"state":"started","outbox":1,"endpoints_present":[True,True]})
            (lab.root/"exit-gate").touch(exist_ok=False)
            raw,err=p.communicate(timeout=15); receipt=json.loads(raw); assert p.returncode!=0
            lab.save(lab.root/"fault-receipt.json",receipt)
            wait_for(lambda:not has_running_pid(pid) and all(retired(x) for x in assigned),"owned process and both endpoints retired")
            wait_for(lambda:not route(),"removed route")
            check_target_exit(mid,receipt,audit(),[entry],live(),pending())
            lab.save(lab.root/"retired-endpoints.json",{"pid":pid,"retired":[True,True],"pid_exited":True,"audit":audit()})
        finally:
            if p.poll() is None:p.kill();p.communicate(timeout=5)
        surv=require(lab.echo("peer-after-exit"),"completed")
        end=snapshot(lab.db);assert end["integrity"]==[("ok",)] and end["live"]==end["outbox"]==0
        return {"old_endpoints_gone":2,"interrupted_id":mid,"peer_completed_id":surv["message_id"],"namespace_observer":"WaitNamedPipe" if sys.platform=="win32" else "proc_net_unix"}
    finally:
        marker.unlink(missing_ok=True)
