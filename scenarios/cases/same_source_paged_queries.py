"""Concurrent callers from one SDK source, without requiring parallel SQL."""
import sys
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from oracles.storage import check_page
from scenarios.cases.source_disconnect import eventually, route_count

CASE={"id":"same_source_paged_queries","title":"Overlapping same-source cursor reads with separate results",
      "families":["E08"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/same_source_page_probe.py",
                 "oracles/ledger.py","oracles/storage.py","scenarios/cases/source_disconnect.py"]}

def run(lab):
    role="samepages"
    script=Path(__file__).resolve().parents[2]/"domains/python/same_source_page_probe.py"
    spec=lab.root/"samepages.json"
    lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                  "args":[str(script),role,str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add(role)
    eventually(lambda:route_count(lab,role+".scan")==1,"same source ready")
    rc,outer=lab.call(role+".scan","ScanPair",{})
    assert rc==0 and outer["status"]=="completed" and outer["data"]=={"scans":["alpha","beta"]},outer
    pages=jsonl(lab.root/"same-source-pages.jsonl")
    assert len(pages)==6 and len({v["receipt"]["message_id"] for v in pages})==6
    for category in ("alpha","beta"):
        events=[v for v in pages if v["category"]==category]
        assert [v["page"] for v in events]==[0,1,2]
        for item in events:
            index=item["page"]
            assert item["receipt"]["status"]=="completed" and item["receipt"]["policy"]=="ephemeral" and item["start_ns"]<item["end_ns"]
            check_page(item["receipt"]["data"],[f"{category}-{i}" for i in range(index*2,index*2+2)],index<2)
            assert [r["data"] for r in item["receipt"]["data"]["items"]]==[{"value":i} for i in range(index*2,index*2+2)]
        assert all(a["end_ns"]<=b["start_ns"] for a,b in zip(events,events[1:]))
    overlap=[(a["receipt"]["message_id"],b["receipt"]["message_id"]) for a in pages for b in pages
             if a["category"]=="alpha" and b["category"]=="beta"
             and max(a["start_ns"],b["start_ns"])<min(a["end_ns"],b["end_ns"])]
    assert overlap,"no actual overlapping same-source SDK request intervals"
    rows=query(lab.db,"SELECT record_id,category FROM store_samepages ORDER BY record_id")
    assert rows==[(f"{c}-{i}",c) for c in ("alpha","beta") for i in range(6)]
    audits=dict(query(lab.db,"SELECT message_id,status FROM audit"))
    assert audits=={outer["message_id"]:"completed"}
    assert all(v["receipt"]["message_id"] not in audits for v in pages)
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    lab.save(lab.root/"same-source-observation.json",{"outer":outer,"overlap":overlap,"rows":rows,
              "completion_order":[(v["category"],v["page"]) for v in pages]})
    return {"same_source_queries":6,"overlapping_pairs":len(overlap),"row_count":12,
            "completion_order":[(v["category"],v["page"]) for v in pages],
            "internal_sql_parallelism_measured":False}
