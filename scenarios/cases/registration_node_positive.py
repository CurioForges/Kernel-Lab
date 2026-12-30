"""Ordinary Node SDK one- and multi-handler discovery and typed calls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
from oracles.ledger import query
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {"id":"registration_node_positive","title":"Node SDK single and multiple handler registration and dispatch",
        "families":["B01"],"scope":"partial family sample","platforms":["linux","windows"],
        "sources":["controller/lab.py","domains/nodejs/registration_positive_probe.cjs","oracles/ledger.py",
                   "scenarios/cases/sdk_pair_routing.py","scenarios/cases/rolling_generation_contracts.py","scenarios/common.py"]}

def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert hashlib.sha256(entry.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==FROZEN_NODE_SHA
    node = shutil.which("node")
    assert node
    probe = Path(__file__).resolve().parents[2]/"domains/nodejs/registration_positive_probe.cjs"
    effects=[]
    schemas={"nodesingle":{"primary":["First"]},"nodemulti":{"primary":["First","Second"],"aux":["Aux"]}}
    for role,schema in schemas.items():
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":node,"args":[str(probe),str(entry),role,str(lab.root)],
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
    actual=[json.loads(line) for line in (lab.root/"node-entries.jsonl").read_bytes().splitlines()]
    assert actual==effects
    for e in effects:
        row,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(e["id"],))
        assert row[:2]==(e["target"],"completed") and json.loads(row[2])==e["result"]
    return {"sdk":"node","schemas":schemas,"effects":effects}
