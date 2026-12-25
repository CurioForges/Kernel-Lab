"""Read an existing log while one ordinary new record waits behind an isolated writer."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time

from oracles.ledger import query, executions
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.common import require

CASE={
    "id":"main_writer_lock_log_query","title":"Public QueryLogs reads committed history before writer release",
    "families":["E08"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/lock_query_probe.py","domains/python/probe.py",
               "oracles/ledger.py","scenarios/cases/delivery_policy_trajectories.py",
               "scenarios/cases/main_writer_lock_control.py","scenarios/common.py"],
}
PREFIX="lab-lock-query-"

def run(lab):
    lab.attach("worker0")
    before=require(lab.echo("query-before"),"completed")
    spec=lab.root/"lockquery.json"
    lab.save(spec,{"domain_id":"lockquery","command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(Path(__file__).resolve().parents[2]/"domains/python/lock_query_probe.py")],
                   "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("lockquery")
    wait_for(lambda:lab.ctl("handlers","--target","lockquery.ready","--json")[1]
             .get("data",{}).get("count")==1,"query fixture registered")
    spool=Path(str(lab.db)+".log-spool.sqlite")
    def history():
        return query(lab.db,"select id,message,source_domain,level from hub_logs where message like ? order by id desc",(PREFIX+"%",))
    def pending():
        return query(spool,"select seq,record from pending_logs where record like ? order by seq",("%"+PREFIX+"pending%",))
    def gate(phase):
        (lab.root/("gate-"+phase)).touch(exist_ok=False)
    def ask(phase,expected):
        path=lab.root/("query-"+phase+".json")
        start=time.monotonic_ns()
        gate(phase)
        wait_for(path.is_file,phase+" query receipt",8)
        finish=time.monotonic_ns()
        receipt=json.loads(path.read_text("utf-8"))
        assert receipt["status"]=="completed",receipt
        rows=receipt["data"]["logs"]
        assert [(r["id"],r["message"],r["source_domain"],r["level"]) for r in rows]==expected,receipt
        assert receipt["data"]["has_more"] is False
        return {"start":start,"finish":finish,"message_id":receipt["message_id"]}
    gate("seed")
    seed=wait_for(history,"seed committed")
    assert len(seed)==1 and seed[0][1:]==(PREFIX+"seed","lockquery","INFO")
    baseline=ask("baseline",seed)
    with closing(sqlite3.connect(lab.db,isolation_level=None,timeout=5)) as held:
        held.execute("BEGIN IMMEDIATE")
        acquired=time.monotonic_ns()
        try:
            busy=competing_writer(lab.db,True)
            gate("emit")
            backlog=wait_for(pending,"one actual durable pending log",5)
            assert len(backlog)==1 and json.loads(backlog[0][1])["message"]==PREFIX+"pending"
            assert history()==seed
            during=ask("during",seed)
            assert pending()==backlog and history()==seed and held.in_transaction
            second_busy=competing_writer(lab.db,True)
            lab.save(lab.root/"held-witness.json",{"seed":seed,"pending":backlog,"busy":[busy,second_busy],
                     "interval":[acquired,during["start"],during["finish"],time.monotonic_ns()]})
        finally:
            held.execute("ROLLBACK")
            released=time.monotonic_ns()
    assert acquired<during["start"]<during["finish"]<released
    final=wait_for(lambda: (rows if len(rows:=history())==2 and not pending() else None),"pending record committed and drained",12)
    assert final[1:]==seed and final[0][1:]==(PREFIX+"pending","lockquery","INFO")
    after=ask("after",final)
    assert len({x["message_id"] for x in (baseline,during,after)})==3
    assert baseline["finish"]<acquired<released<after["start"]
    business=require(lab.echo("query-after"),"completed")
    assert [(r["id"],r["message_id"]) for r in executions(lab.root)]==[("query-before",before["message_id"]),("query-after",business["message_id"])]
    assert query(lab.db,"pragma integrity_check")==[("ok",)]
    assert query(spool,"pragma integrity_check")==[("ok",)]
    lab.save(lab.root/"query-witness.json",{"seed":seed,"final":final,"interval":[acquired,released],
             "baseline":baseline,"during":during,"after":after,"business":[before,business]})
    return {"query_during_held_lock":True,"actual_pending_rows":1,"drained_rows":2,"ordinary_controls":2}
