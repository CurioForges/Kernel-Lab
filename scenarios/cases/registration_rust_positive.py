"""Ordinary Rust SDK one- and multi-handler discovery and typed calls."""
import hashlib
import json
import os
from pathlib import Path
from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {"id":"registration_rust_positive","title":"Rust SDK single and multiple handler registration and dispatch",
        "families":["B01"],"scope":"partial family sample","platforms":["linux","windows"],
        "sources":["controller/lab.py","domains/registration_rust_positive_probe.rs","oracles/ledger.py",
                   "scenarios/cases/rolling_generation_contracts.py","scenarios/common.py"]}

def run(lab):
    binary=Path(os.environ["LAB_RUST_REGISTRATION_PROBE"]).resolve(strict=True)
    digest=hashlib.sha256(binary.read_bytes()).hexdigest()
    assert digest==os.environ["LAB_RUST_REGISTRATION_SHA256"]
    effects=[]
    schemas={"rustsingle":{"primary":["First"]},"rustmulti":{"primary":["First","Second"],"aux":["Aux"]}}
    for role,schema in schemas.items():
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":str(binary),"args":[role,str(lab.root)],
                       "working_dir":str(lab.root),"env":{},"auto_restart":False})
        rc,reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0 and reply["ok"],reply
        lab.names.add(role)
        def catalog():
            rc,out=lab.ctl("handlers","--domain",role,"--view","full","--json")
            assert rc==0 and out["ok"],out
            return out["data"]["handlers"]
        wait_for(lambda: len(catalog())==len(schema),role+" Ready")
        rows={r["handler"]:r for r in catalog()}
        assert set(rows)==set(schema)
        for handler,kinds in schema.items():
            target=role+"."+handler
            messages=[]
            for kind in kinds:
                data={"token":kind}
                result={"role":role,"handler":handler,"kind":kind}
                messages.append({"message_type":kind,"params_schema":{"const":{}},"data_schema":{"const":data},
                                 "result_schema":{"const":result},"example":{"params":{},"data":data,"result":result}})
                out=require(lab.call(target,kind,data),"completed")
                assert out["target"]==target and out["data"]==result
                effects.append({"id":out["message_id"],"target":target,"data":data,"result":result})
            assert rows[handler]["status"]=="active" and rows[handler]["target"]==target
            assert rows[handler]["contract"]=={"name":handler,"purpose":role+" "+handler,"version":1,"messages":messages}
    assert len({e["id"] for e in effects})==4
    actual=[json.loads(line) for line in (lab.root/"rust-entries.jsonl").read_bytes().splitlines()]
    assert actual==effects
    for e in effects:
        row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(e["id"],))
        assert row[:2]==(e["target"],"completed") and json.loads(row[2])==e["result"]
    return {"sdk":"rust","schemas":schemas,"effects":effects,"rust_probe_sha256":digest}
