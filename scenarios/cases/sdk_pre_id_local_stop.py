"""Independent local timeout/cancel after actual submission, before any ID receipt."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from oracles.ledger import executions, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.common import require

CASE = {"id":"sdk_pre_id_local_stop","title":"Local wait stops before authoritative ID without business retry",
        "families":["L02"],"scope":"partial family sample","platforms":["windows","linux"],
        "sources":["controller/lab.py","domains/python/probe.py","domains/python/pre_id_stop_probe.py",
                   "oracles/ledger.py","scenarios/common.py",
                   "scenarios/cases/delivery_policy_trajectories.py","scenarios/cases/main_writer_lock_control.py"]}

def run(lab):
    lab.attach("worker0")
    script = Path(__file__).resolve().parents[2]/"domains/python/pre_id_stop_probe.py"
    spec = lab.root/"source.json"
    lab.save(spec, {"domain_id":"source","command":sys.executable,"working_dir":str(lab.root),
                    "args":[str(script)],"auto_restart":False,"env":{"PYTHONPATH":str(lab.sdk)}})
    assert lab.ctl("attach","--spec",str(spec))[0] == 0
    lab.names.add("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.ready","--json")[1].get("data",{}).get("count")==1,"source ready")
    assert require(lab.call("source.ready","Ready",{}),"completed")["data"] == {"ready":True}
    def read(name):
        path=lab.root/(name+".json")
        return wait_for(lambda:path.exists() and json.loads(path.read_bytes()),name)
    def pending():
        return [query(lab.db,"SELECT count(*) FROM "+t)[0][0] for t in ("messages","kernel_outbox")]
    before=require(lab.echo("pre-id-control-before"),"completed")
    results=[]
    for label in ("timeout","cancel"):
        assert pending()==[0,0]
        with closing(sqlite3.connect(lab.db,timeout=5,isolation_level=None)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            try:
                assert competing_writer(lab.db, True)=="SQLITE_BUSY"
                (lab.root/("go-"+label)).touch(exist_ok=False)
                cut=read("stopped-"+label)
                assert cut["decision"]==label and cut["receipt_count"]==0
                assert pending()==[0,0]
                assert not [r for r in executions(lab.root) if r["id"]=="pre-id-"+label]
                assert competing_writer(lab.db, True)=="SQLITE_BUSY"
                lab.save(lab.root/("locked-"+label+".json"),{"cut":cut,"pending":[0,0],"target_entries":0,"independent_writer":"SQLITE_BUSY"})
            finally:
                lock.execute("ROLLBACK")
        done=read("finished-"+label)
        r=done["result"];mid=r["message_id"]
        assert r["status"]=="completed" and done["seq"]==cut["seq"]
        assert [x["status"] for x in done["receipts"]]==["sent","received","started","completed"]
        assert all(x["message_id"]==mid and x["seq"]==cut["seq"] for x in done["receipts"])
        row, = query(lab.db,"SELECT status,data FROM audit WHERE message_id=?",(mid,))
        assert row[0]=="completed" and json.loads(row[1])==r["data"]
        assert [x["message_id"] for x in executions(lab.root) if x["id"]=="pre-id-"+label]==[mid]
        assert pending()==[0,0]
        results.append(mid)
    done=read("done")
    assert [x["label"] for x in done["writes"]]==["pre-id-timeout","pre-id-cancel"]
    assert len({x["seq"] for x in done["writes"]})==2 and len(done["receipts"])==8
    after=require(lab.echo("pre-id-control-after"),"completed")
    assert len(set([before["message_id"],*results,after["message_id"]]))==4
    assert [r["id"] for r in executions(lab.root)]==["pre-id-control-before","pre-id-timeout","pre-id-cancel","pre-id-control-after"]
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    return {"local_decisions":["timeout","cancel"],"actual_send_writes":2,"terminal_receipts":2,
            "observed_id_before_local_stop":False,"explicit_retry":False}
