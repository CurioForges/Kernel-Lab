"""Check complete allowed page views during one bounded public SDK write/query overlap."""
import json
import sys
from pathlib import Path
from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
from oracles.storage import check_page

CASE={"id":"storage_page_single_write_overlap","title":"Gated single ordinary writer and page query return a coherent view",
      "families":["F10"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/storage_page_window_probe.py","oracles/ledger.py","oracles/storage.py",
                  "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}

def run(lab):
    role="pagewindow"
    probe=Path(__file__).resolve().parents[2]/"domains/python/storage_page_window_probe.py"
    spec=lab.root/(role+".json")
    lab.save(spec,{"domain_id":role,"command":sys.executable,"args":[str(probe)],"working_dir":str(lab.root),
                   "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,out=lab.ctl("attach","--spec",str(spec))
    assert rc==0 and out["ok"]
    lab.names.add(role)
    wait_for(lambda:lab.ctl("handlers","--target",role+".exercise","--json")[1].get("data",{}).get("count")==1,role+" Ready")
    outer_receipts=[]
    def invoke(action):
        reply=require(lab.call(role+".exercise","Exercise",{"action":action}),"completed")
        outer_receipts.append(reply)
        return reply["data"]
    def model():
        return {key:json.loads(data) for key,data in query(lab.db,"SELECT record_id,data FROM store_pagewindow WHERE category='proof'")}
    def project(rows):
        return [[key,rows[key]] for key in sorted(rows,key=lambda k:(rows[k]["rank"],k))[:2]]
    def actual(receipt):
        assert receipt["status"]=="completed"
        data=receipt["data"]
        items=[[x["record_id"],x["data"]] for x in data["items"]]
        check_page(data,[x[0] for x in items],True)
        return items
    seed=invoke("seed")["receipts"]
    assert len(seed)==4 and all(x["status"]=="completed" and x["data"]["inserted"] for x in seed)
    before=model()
    assert before=={ident:{"rank":rank,"marker":"old-"+ident} for ident,rank in (("a",10),("b",20),("c",30),("d",40))}
    lab.save(lab.root/"page-before.json",before)
    before_page=invoke("page")["receipt"]
    assert actual(before_page)==project(before)
    race=invoke("race")
    assert race==json.loads((lab.root/"page-race.json").read_bytes())
    w,q=race["pair"]
    assert (w["kind"],q["kind"])==("write","page")
    assert w["receipt"]["status"]=="completed"
    assert race["gate_ns"]<=min(w["start_ns"],q["start_ns"])
    overlap=min(w["end_ns"],q["end_ns"])-max(w["start_ns"],q["start_ns"])
    assert overlap>0,"no measured client request overlap"
    after=model()
    assert after=={**before,"c":{"rank":5,"marker":"new-c"}}
    lab.save(lab.root/"page-after.json",after)
    observed=actual(q["receipt"])
    assert observed in (project(before),project(after))
    after_page=invoke("page")["receipt"]
    assert actual(after_page)==project(after)
    receipts=seed+[before_page,w["receipt"],q["receipt"],after_page]
    assert len({r["message_id"] for r in receipts})==8
    for reply in receipts:
        assert reply["target"]=="kernel.storage" and reply["status"]=="completed"
    for reply in outer_receipts:
        row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(reply["message_id"],))
        assert row[:2]==(role+".exercise","completed") and json.loads(row[2])==reply["data"]
    return {"observed":observed,"before":project(before),"after":project(after),"client_overlap_ns":overlap,
            "storage_ids":[x["message_id"] for x in receipts]}
