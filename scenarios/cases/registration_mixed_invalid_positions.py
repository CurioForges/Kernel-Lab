"""Reject an ordinary invalid-first or invalid-middle mixed registration without partial route publication."""
import sys,json
from pathlib import Path
from oracles.ledger import jsonl,query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
CASE={"id":"registration_mixed_invalid_positions","title":"Invalid first or middle registration leaves valid items absent",
      "families":["B02"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/registration_position_probe.py","oracles/ledger.py",
                 "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}
def run(lab):
    role="positionlab"
    probe=Path(__file__).resolve().parents[2]/"domains/python/registration_position_probe.py"
    spec=lab.root/"position.json"
    lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                  "args":[str(probe),role,str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,rep=lab.ctl("attach","--spec",str(spec))
    assert rc==0 and rep["ok"],rep
    lab.names.add(role)
    def catalog():
        rc,rep=lab.ctl("handlers","--domain",role,"--view","full","--json")
        assert rc==0 and rep["ok"],rep
        return rep["data"]
    wait_for(lambda:catalog()["count"]==2,"both fixture routes ready")
    base=catalog()
    expected=[role+".attempt",role+".existing"]
    assert base["routes"]==expected
    entries=[]
    def call(route,expected_status):
        rep=require(lab.call(role+"."+route,"Check",{}),expected_status)
        row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(rep["message_id"],))
        assert row[:2]==(role+"."+route,expected_status) and json.loads(row[2])==rep["data"]
        return rep
    def existing():
        rep=call("existing","completed")
        assert rep["data"]=={"existing":True}
        entries.append({"message_id":rep["message_id"],"handler":"existing"})
    existing()
    for pos in ("first","middle"):
        for label in ("left","right"):
            call(pos+"_"+label,"target_invalid")
    rep=call("attempt","completed")
    results=rep["data"]["results"]
    assert [r["position"] for r in results]==["first","middle"]
    for row in results:
        pos=row["position"]
        names=[x["name"] for x in row["batch"]]
        bad=pos+"_bad"
        assert names==([bad,pos+"_left",pos+"_right"] if pos=="first" else [pos+"_left",bad,pos+"_right"])
        assert row["before"]==row["after"]==base
        receipt=row["receipt"]
        assert receipt["status"]=="contract_invalid"
        assert receipt["data"]["target"]==role+"."+bad and receipt["data"]["field"]=="purpose",receipt
        for label in ("left","right"):
            call(pos+"_"+label,"target_invalid")
    assert catalog()==base
    existing()
    assert jsonl(lab.root/"entries.jsonl")==entries
    lab.save(lab.root/"position-evidence.json",{"baseline":base,"results":results,"entries":entries})
    return {"positions":["first","middle"],"valid_candidates_unavailable":8,"existing_calls":2}
