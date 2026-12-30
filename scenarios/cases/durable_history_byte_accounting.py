"""Account for retained history bytes separately from ordinary drained work."""
from collections import Counter
import json
import sqlite3
from contextlib import closing
from oracles.ledger import jsonl, snapshot
from scenarios.cases.bounded_mixed_delivery import attach

CASE={"id":"durable_history_byte_accounting","title":"Actual audit data bytes versus independently expected mixed-policy history",
      "families":["E10"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/mixed_load_probe.py","oracles/ledger.py","scenarios/cases/bounded_mixed_delivery.py"]}

def encoded(v):
    return json.dumps(v,ensure_ascii=False,separators=(",",":")).encode("utf-8")

def sample(db):
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as c:
        c.execute("BEGIN")
        audit=c.execute("SELECT message_id,message_type,status,data,length(CAST(data AS BLOB)) FROM audit ORDER BY message_id").fetchall()
        counts={t:c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("messages","kernel_outbox")}
        space={k:c.execute("PRAGMA "+k).fetchone()[0] for k in ("page_count","page_size","freelist_count")}
        # dbstat is optional in the independent reader, not a product requirement.
        try:
            space["audit_pages"]=c.execute("SELECT count(*),sum(pgsize),sum(payload),sum(unused) FROM dbstat WHERE name='audit'").fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" not in str(exc):
                raise
            space["audit_pages"]=None
        c.rollback()
    return {"audit":audit,"data_bytes":sum(row[4] for row in audit),"queues":counts,"space":space}

def run(lab):
    attach(lab,"mixworker","echo")
    attach(lab,"mixsource","batch")
    base=sample(lab.db)
    assert base["audit"]==[] and base["data_bytes"]==0 and base["queues"]=={"messages":0,"kernel_outbox":0}
    evidence={"base":base,"rounds":[]}
    expected={}
    labels={}
    seen=set()
    for phase in ("short","longer-history-label","third-independent-history-label"):
        rc,reply=lab.call("mixsource.batch","RunMixed",{"phase":phase,"count":6})
        assert rc==0 and reply["status"]=="completed" and reply["data"]=={"count":6}
        expected[reply["message_id"]]=("RunMixed",{"count":6})
        for i in range(6):
            label=f"{phase}-{i}"
            labels[label]=("Durable","Volatile","Ephemeral")[i%3]
        sent=jsonl(lab.root/"mix-sent.jsonl")
        worked=jsonl(lab.root/"mix-worker.jsonl")
        results=jsonl(lab.root/"mix-results.jsonl")
        assert Counter(map(tuple,worked))==Counter(map(tuple,sent))
        assert len(sent)==len(results)==len(labels) and {label:kind for label,_,kind in sent}==labels
        ids={label:mid for label,mid,_ in sent}
        assert len(set(ids.values()))==len(ids)
        for label,receipt in results:
            assert receipt["message_id"]==ids[label] and receipt["status"]=="completed" and receipt["data"]=={"label":label}
        for label,mid,kind in sent:
            if kind=="Durable" and mid not in expected:
                expected[mid]=(kind,{"label":label})
        assert set(expected).isdisjoint({mid for _,mid,kind in sent if kind!="Durable"})
        cut=sample(lab.db)
        assert cut["queues"]==base["queues"]
        rows={mid:(kind,status,data,n) for mid,kind,status,data,n in cut["audit"]}
        assert len(rows)==len(expected)==len(cut["audit"])
        assert set(rows)==set(expected)
        for mid,(kind,payload) in expected.items():
            assert rows[mid]==(kind,"completed",encoded(payload).decode(),len(encoded(payload)))
        predicted=sum(len(encoded(payload)) for _,payload in expected.values())
        assert cut["data_bytes"]==predicted and predicted>sum(len(encoded(payload)) for mid,(_,payload) in expected.items() if mid in seen)
        if cut["space"]["audit_pages"] is not None:
            pages,allocated,payload,unused=cut["space"]["audit_pages"]
            assert allocated==pages*cut["space"]["page_size"] and payload>=predicted and unused>=0
        seen=set(expected)
        evidence["rounds"].append({"phase":phase,"outer":reply,"predicted_data_bytes":predicted,"actual":cut})
        lab.save(lab.root/"history-byte-checks.json",evidence)
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    return {"audit_records":[len(r["actual"]["audit"]) for r in evidence["rounds"]],
            "expected_data_bytes":[r["predicted_data_bytes"] for r in evidence["rounds"]],
            "actual_data_bytes":[r["actual"]["data_bytes"] for r in evidence["rounds"]],
            "physical_pages_context_only":True,"temporary_spool_exercised":False}
