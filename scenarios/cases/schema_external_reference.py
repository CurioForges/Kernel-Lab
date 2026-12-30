"""Observe the public rejection and unchanged local-reference control."""
import json
from pathlib import Path
import sys
from oracles.ledger import jsonl,query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE={"id":"schema_external_reference","title":"External schema reference rejected while local schema remains callable",
      "families":["B04"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/schema_external_reference_probe.py","oracles/ledger.py",
                 "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}

def run(lab):
    role="refprobe"
    probe=Path(__file__).resolve().parents[2]/"domains/python/schema_external_reference_probe.py"
    spec=lab.root/"refprobe.json"
    lab.save(spec,{"domain_id":role,"working_dir":str(lab.root),"command":sys.executable,
                   "args":[str(probe),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,reply=lab.ctl("attach","--spec",str(spec))
    assert rc==0 and reply["ok"],reply
    lab.names.add(role)
    def catalog():
        rc,rep=lab.ctl("handlers","--domain",role,"--view","full","--json")
        assert rc==0 and rep["ok"],rep
        return rep["data"]
    before=wait_for(lambda:(d if (d:=catalog())["count"]==2 else None),"local reference fixture ready")
    assert before["routes"]==["refprobe.check","refprobe.local"]
    local=next(x for x in before["handlers"] if x["handler"]=="local")
    assert local["contract"]["messages"][0]["data_schema"]=={"$defs":{"value":{"type":"integer"}},"$ref":"#/$defs/value"}
    positive=require(lab.call("refprobe.local","Count",7),"completed")
    outer=require(lab.call("refprobe.check","Check",{}),"completed")
    attempt=outer["data"]
    assert attempt["candidate"]["messages"][0]["data_schema"]=={"$ref":"urn:atelier-lab:external-schema"}
    negative=attempt["receipt"]
    assert negative["status"]=="contract_invalid"
    assert negative["data"]=={"error":"unsupported_handler_schema","target":"refprobe.external",
        "message_type":"Count","field":"data_schema","schema_path":""},negative
    assert catalog()==before
    absent=require(lab.call("refprobe.external","Count",7),"target_invalid")
    after=require(lab.call("refprobe.local","Count",9),"completed")
    assert positive["data"]==7 and after["data"]==9
    assert jsonl(lab.root/"entries.jsonl")==[{"id":r["message_id"],"value":r["data"]} for r in (positive,after)]
    for r in (positive,outer,absent,after):
        found,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(r["message_id"],))
        assert found[:2]==(r["target"],r["status"]) and json.loads(found[2])==r["data"]
    assert catalog()==before
    lab.save(lab.root/"reference-evidence.json",{"catalog":before,"outer":outer,"positive":[positive,after],"absent":absent})
    return {"external_reference_rejected":True,"local_controls":2,"actual_entries":2,"catalog_unchanged":True}
