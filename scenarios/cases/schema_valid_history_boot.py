"""Check normal startup with valid previously committed history and unchanged schema."""
import json
import sqlite3
from contextlib import closing

from oracles.ledger import query, executions, snapshot
from scenarios.common import require

CASE = {"id":"schema_valid_history_boot","title":"Valid persisted schema and history allow normal restart",
        "families":["A08"],"scope":"partial family sample","platforms":["windows","linux"],
        "sources":["controller/lab.py","domains/python/probe.py","oracles/ledger.py","scenarios/common.py"]}

def state(db):
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as cx:
        assert cx.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
        schema=cx.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
        audit=cx.execute("SELECT message_id,target,status,data FROM audit ORDER BY message_id").fetchall()
        stored=cx.execute("SELECT record_id,message_id,data FROM store_worker0 ORDER BY record_id").fetchall()
        return {"schema":[list(x) for x in schema],"audit":[list(x) for x in audit],"stored":[list(x) for x in stored]}

def run(lab):
    lab.attach("worker0","original")
    first=require(lab.echo("valid-history-seed","store"),"completed")
    assert first["data"]=={"id":"valid-history-seed","role":"worker0","generation":"original"}
    read=require(lab.call("worker0.read","Read",{}),"completed")
    assert [(x["record_id"],x["data"]) for x in read["data"]["items"]]==[("valid-history-seed",{"id":"valid-history-seed"})]
    original_pid=lab.p.pid
    lab.close()
    assert lab.p.poll() is not None
    before=state(lab.db)
    lab.save(lab.root/"valid-before.json",before)
    lab.start()
    assert lab.p.poll() is None and lab.p.pid!=original_pid
    rc,ping=lab.ctl("ping")
    assert rc==0 and ping["data"]["pong"] is True
    rc,listing=lab.ctl("list")
    assert rc==0 and listing["data"]["domains"]==[]
    after=state(lab.db)
    lab.save(lab.root/"valid-after-boot.json",after)
    assert after==before
    lab.attach("worker0","fresh")
    prior=require(lab.call("worker0.read","Read",{}),"completed")
    assert [(x["record_id"],x["data"]) for x in prior["data"]["items"]]==[("valid-history-seed",{"id":"valid-history-seed"})]
    second=require(lab.echo("valid-history-new","store"),"completed")
    assert second["data"]=={"id":"valid-history-new","role":"worker0","generation":"fresh"}
    final=require(lab.call("worker0.read","Read",{}),"completed")
    assert sorted((x["record_id"],x["data"]) for x in final["data"]["items"])==[
        ("valid-history-new",{"id":"valid-history-new"}),("valid-history-seed",{"id":"valid-history-seed"})]
    assert [x["message_id"] for x in executions(lab.root)]==[first["message_id"],second["message_id"]]
    end=state(lab.db)
    assert end["schema"]==before["schema"] and all(row in end["audit"] for row in before["audit"])
    assert all(row in end["stored"] for row in before["stored"])
    ids=[r["message_id"] for r in (first,read,prior,second,final)]
    assert len(set(ids))==5
    for reply in (first,read,prior,second,final):
        row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(reply["message_id"],))
        assert row[:2]==(reply["target"],"completed") and json.loads(row[2])==reply["data"]
    ledger=snapshot(lab.db)
    assert ledger["integrity"]==[("ok",)] and ledger["live"]==ledger["outbox"]==0
    lab.save(lab.root/"valid-final.json",end)
    return {"old_pid":original_pid,"new_pid":lab.p.pid,"history_unchanged_on_start":True,"message_ids":ids}
