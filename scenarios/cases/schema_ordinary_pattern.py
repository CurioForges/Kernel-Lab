"""Compare ordinary pattern validation with a plain string control."""
import sys,json
from pathlib import Path
from oracles.ledger import jsonl,query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
CASE={"id":"schema_ordinary_pattern","title":"Ordinary inventory label pattern uses public schema validation",
      "families":["B04"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/schema_ordinary_pattern_probe.py","oracles/ledger.py",
                 "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}
def run(lab):
    role="labelprobe"
    probe=Path(__file__).resolve().parents[2]/"domains/python/schema_ordinary_pattern_probe.py"
    spec=lab.root/"labelprobe.json"
    lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(probe),role,str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,out=lab.ctl("attach","--spec",str(spec))
    assert rc==0 and out["ok"]
    lab.names.add(role)
    def catalog():
        rc,out=lab.ctl("handlers","--domain",role,"--view","full","--json")
        assert rc==0 and out["ok"]
        return {x["handler"]:x["contract"]["messages"][0] for x in out["data"]["handlers"]}
    wait_for(lambda:len(catalog())==2,"both label handlers ready")
    cat=catalog()
    assert cat["pattern"]["data_schema"]=={"type":"string","pattern":"^[A-Z]{2}-[0-9]{3}$"}
    assert cat["control"]["data_schema"]=={"type":"string"}
    cases=[("pattern","AB-123","completed"),("control","AB-12","completed"),
           ("pattern","AB-12","contract_invalid"),("pattern","ZZ-000","completed")]
    entries=[];rows=[]
    for handler,value,status in cases:
        target=role+"."+handler
        reply=require(lab.call(target,"Label",value),status)
        mid=reply["message_id"]
        if status=="completed":
            assert reply["data"]==value
            entries.append({"id":mid,"handler":handler,"value":value})
        else:
            assert reply["data"]["field"]=="data",reply
        db,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(mid,))
        assert db[:2]==(target,status) and json.loads(db[2])==reply["data"]
        rows.append({"message_id":mid,"target":target,"input":value,"status":status,"result":reply["data"]})
    assert len({x["message_id"] for x in rows})==4
    assert jsonl(lab.root/"entries.jsonl")==entries
    lab.save(lab.root/"pattern-evidence.json",{"catalog":cat,"rows":rows,"entries":entries})
    return {"ordinary_pattern":True,"completed":3,"contract_invalid":1,"actual_entries":3}
