"""Ordinary new request overlaps a retained orphan; real results remain separately associated."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from oracles.ledger import executions, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.common import require

CASE={"id":"sdk_orphan_new_request","title":"Separate association of late orphan and new pending SDK request",
      "families":["L04"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/probe.py","domains/python/orphan_new_request_probe.py",
                 "oracles/ledger.py","scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py",
                 "scenarios/cases/main_writer_lock_control.py"]}

def run(lab):
    lab.attach("worker0")
    spec=lab.root/"source.json"
    script=Path(__file__).resolve().parents[2]/"domains/python/orphan_new_request_probe.py"
    lab.save(spec,{"domain_id":"source","command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(script)],"auto_restart":False,"env":{"PYTHONPATH":str(lab.sdk)}})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.ready","--json")[1].get("data",{}).get("count")==1,"source ready")
    require(lab.call("source.ready","Ready",{}),"completed")
    before=require(lab.echo("overlap-control-before"),"completed")
    def read(name):
        p=lab.root/(name+".json")
        return wait_for(lambda:p.exists() and json.loads(p.read_bytes()),name)
    def pending():
        return [query(lab.db,"SELECT count(*) FROM "+t)[0][0] for t in ("messages","kernel_outbox")]
    assert pending()==[0,0]
    with closing(sqlite3.connect(lab.db,timeout=5,isolation_level=None)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            assert competing_writer(lab.db,True)=="SQLITE_BUSY"
            (lab.root/"go-overlap").touch(exist_ok=False)
            cut=read("overlap")
            assert not cut["receipts"]
            assert [x["label"] for x in cut["writes"]]==["old-orphan","new-active"]
            assert (cut["stats"]["pending"],cut["stats"]["orphans"],cut["stats"]["results"])==(1,1,0)
            assert pending()==[0,0]
            assert [x["id"] for x in executions(lab.root)]==["overlap-control-before"]
            assert competing_writer(lab.db,True)=="SQLITE_BUSY"
            lab.save(lab.root/"independent-overlap.json",{"cut":cut,"live_outbox":[0,0],"target_entries":0,"writer":"SQLITE_BUSY"})
        finally:
            lock.execute("ROLLBACK")
    d=read("done")
    assert d["writes"]==cut["writes"] and len(d["receipts"])==8
    old,new=d["matched"]["old-orphan"],d["matched"]["new-active"]
    assert old!=new and d["results"]["old"]["message_id"]==old and d["results"]["new"]["message_id"]==new
    for k,v in d["results"].items():
        row,=query(lab.db,"SELECT status,data FROM audit WHERE message_id=?",(v["message_id"],))
        assert row[0]=="completed" and json.loads(row[1])==v["data"]
    after=require(lab.echo("overlap-control-after"),"completed")
    seen=executions(lab.root)
    assert len(seen)==4
    assert {x["id"]:x["message_id"] for x in seen}=={"overlap-control-before":before["message_id"],
                 "old-orphan":old,"new-active":new,"overlap-control-after":after["message_id"]}
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    return {"overlap":{"pending":1,"orphan":1},"actual_writes":2,"receipt_events":8,
            "both_completed":True,"distinct_ids":True,"local_slots_drained":True,
            "capacity_limit_exercised":False}
