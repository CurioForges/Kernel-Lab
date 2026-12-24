"""Check an invalid mixed registration cannot replace an existing ordinary handler's contract."""
import sys,json
from pathlib import Path
from oracles.ledger import jsonl,query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
CASE={"id":"registration_rejected_override","title":"Rejected same-domain contract replacement preserves existing route",
      "families":["B02"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/registration_override_probe.py","oracles/ledger.py",
                 "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}
def run(lab):
    role="overridelab"
    probe=Path(__file__).resolve().parents[2]/"domains/python/registration_override_probe.py"
    spec=lab.root/"override.json"
    lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                  "args":[str(probe),role,str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,rep=lab.ctl("attach","--spec",str(spec))
    assert rc==0 and rep["ok"],rep
    lab.names.add(role)
    def catalog():
        rc,rep=lab.ctl("handlers","--domain",role,"--view","full","--json")
        assert rc==0 and rep["ok"]
        return rep["data"]
    wait_for(lambda:catalog()["count"]==2,"both baseline routes ready")
    base=catalog()
    assert base["routes"]==[role+".attempt",role+".existing"]
    existing=next(x for x in base["handlers"] if x["handler"]=="existing")
    assert existing["contract"]["version"]==1 and existing["contract"]["messages"][0]["message_type"]=="Old"
    entries=[]
    def call(route,kind,status):
        rep=require(lab.call(role+"."+route,kind,{}),status)
        row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(rep["message_id"],))
        assert row[:2]==(role+"."+route,status) and json.loads(row[2])==rep["data"]
        return rep
    def control():
        r=call("existing","Old","completed");assert r["data"]=={"old":True}
        entries.append({"id":r["message_id"],"kind":"Old"})
        call("existing","New","contract_invalid")
        call("candidate","New","target_invalid")
    control()
    proof=call("attempt","Attempt","completed")["data"]
    assert proof["before"]==proof["after"]==base
    batch=proof["batch"]
    assert batch[0]["name"]=="existing" and batch[0]["version"]==2 and batch[0]["messages"][0]["message_type"]=="New"
    assert proof["receipt"]["status"]=="contract_invalid" and proof["receipt"]["data"]["target"]==role+".invalid"
    assert proof["receipt"]["data"]["field"]=="purpose"
    control()
    assert catalog()==base
    assert jsonl(lab.root/"entries.jsonl")==entries
    lab.save(lab.root/"override-evidence.json",{"baseline":base,"attempt":proof,"entries":entries})
    return {"existing_contract_unchanged":True,"old_calls":2,"new_type_and_new_route_unavailable":4}
