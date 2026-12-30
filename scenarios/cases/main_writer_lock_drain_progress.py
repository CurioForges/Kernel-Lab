"""Unrelated SDK request and control route before release and after actual log drain."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.cases.main_writer_lock_control import competing_writer

CASE={"id":"main_writer_lock_drain_progress","title":"Unrelated business and control progress across actual log drain",
      "families":["E08"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/lock_progress_probe.py",
                 "domains/python/delivery_request_policy_probe.py","domains/python/probe.py",
                 "oracles/ledger.py","scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py",
                 "scenarios/cases/main_writer_lock_control.py"]}

def run(lab):
    lab.attach("worker0")
    before=require(lab.echo("drain-before"),"completed")
    fixtures=Path(__file__).resolve().parents[2]/"domains/python"
    for role,script,args,handler in (("target","delivery_request_policy_probe.py",["target"],"work"),
                                     ("lockprogress","lock_progress_probe.py",[],"ready")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(fixtures/script),*args],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        assert lab.ctl("attach","--spec",str(spec))[0]==0
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1]["data"]["count"]==1,role)
    spool=Path(str(lab.db)+".log-spool.sqlite")
    def pending():
        return query(spool,"select seq,record from pending_logs where record like '%lab-lock-progress-pending%'")
    def history():
        return query(lab.db,"select id,message,source_domain,level from hub_logs where message='lab-lock-progress-pending'")
    def route():
        rc,r=lab.cli("control","handlers","--target","target.work","--view","full","--json","--pipe",lab.pipe,timeout=5)
        assert rc==0 and r["data"]["count"]==1,r
        return r["data"]
    initial=route()
    def probe(phase):
        begin=time.monotonic_ns()
        route_data=route()
        assert route_data==initial
        (lab.root/("gate-"+phase)).touch(exist_ok=False)
        path=lab.root/("receipt-"+phase+".json")
        wait_for(path.is_file,phase+" returned",6)
        r=json.loads(path.read_bytes())
        assert r["status"]=="completed" and r["target"]=="target.work" and r["policy"]=="ephemeral",r
        assert r["data"]=={"marker":phase,"kind":"Ephemeral"}
        assert not query(lab.db,"select message_id from audit where message_id=?",(r["message_id"],))
        return {"start":begin,"finish":time.monotonic_ns(),"route":route_data,"receipt":r}
    with closing(sqlite3.connect(lab.db,isolation_level=None,timeout=5)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        acquired=time.monotonic_ns()
        try:
            busy=competing_writer(lab.db,True)
            (lab.root/"gate-emit").touch(exist_ok=False)
            backlog=wait_for(pending,"one ordinary pending log",5)
            assert len(backlog)==1 and not history()
            held=probe("held")
            assert pending()==backlog and not history() and lock.in_transaction
            busy2=competing_writer(lab.db,True)
            lab.save(lab.root/"held-progress.json",{"pending":backlog,"probe":held,"busy":[busy,busy2],"acquired":acquired})
        finally:
            lock.execute("ROLLBACK")
            released=time.monotonic_ns()
    assert acquired<held["start"]<held["finish"]<released
    final=wait_for(lambda: (rows if len(rows:=history())==1 and not pending() else None),"actual import and drain",12)
    assert final[0][1:]==("lab-lock-progress-pending","lockprogress","INFO")
    cursor=query(lab.db,"select max(last_seq) from kernel_log_import")[0][0]
    assert cursor>=backlog[0][0]
    drained=probe("drained")
    after=require(lab.echo("drain-after"),"completed")
    assert released<drained["start"]<drained["finish"]
    assert jsonl(lab.root/"executed.jsonl")==[{"message_id":x["receipt"]["message_id"],"result":x["receipt"]["data"]} for x in (held,drained)]
    assert query(lab.db,"pragma integrity_check")==[("ok",)] and query(spool,"pragma integrity_check")==[("ok",)]
    lab.save(lab.root/"drained-progress.json",{"initial":initial,"held":held,"drained":drained,"released":released,
             "history":final,"cursor":cursor,"remaining":pending(),"business":[before,after]})
    return {"held_ephemeral_completed":True,"drained_ephemeral_completed":True,"control_routes_unchanged":True,"imported_log":1}
