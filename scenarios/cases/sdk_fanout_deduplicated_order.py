"""Normal public SDK fanout keeps first occurrence ordering for repeated destinations."""
import json
import sys
from pathlib import Path
from oracles.ledger import query, jsonl
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE={"id":"sdk_fanout_deduplicated_order","title":"Ordinary SDK fanout preserves destination order",
      "families":["C02"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/sdk_fanout_order_probe.py","oracles/ledger.py",
                 "scenarios/cases/rolling_generation_contracts.py","scenarios/common.py"]}

def run(lab):
    probe=Path(__file__).resolve().parents[2]/"domains/python/sdk_fanout_order_probe.py"
    for role,handler in (("fan_a","work"),("fan_b","work"),("fan_c","work"),("fan_order","drive")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"args":[str(probe),role],"working_dir":str(lab.root),
                       "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,out=lab.ctl("attach","--spec",str(spec))
        assert rc==0 and out["ok"]
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1].get("data",{}).get("count")==1,role+" Ready")
    variants={"unique":["fan_c.work","fan_a.work","fan_b.work"],
              "duplicate_adjacent":["fan_b.work","fan_b.work","fan_c.work","fan_a.work"],
              "duplicate_separated":["fan_c.work","fan_b.work","fan_c.work","fan_a.work","fan_b.work"]}
    ids=set(); logical=set(); evidence={}; expected={k:[] for k in ("fan_a","fan_b","fan_c")}
    for variant,targets in variants.items():
        data={"variant":variant}
        outer=require(lab.call("fan_order.drive","Drive",data),"completed")
        v=outer["data"]
        assert v["requested"]==targets
        ordered=list(dict.fromkeys(targets))
        assert len(v["ids"])==len(v["results"])==len(ordered)==3
        assert [x["target"] for x in v["results"]]==ordered
        assert [x["message_id"] for x in v["results"]]==v["ids"]
        assert len(set(v["ids"]))==3 and not ids.intersection(v["ids"])
        ids.update(v["ids"])
        receipts=jsonl(lab.root/"fan-order-receipts.jsonl")
        group=set()
        for target,res in zip(ordered,v["results"],strict=True):
            mid=res["message_id"]
            assert res["status"]=="completed" and res["data"]=={"target":target,"echo":data}
            stages=[r for r in receipts if r["message_id"]==mid]
            assert [r["status"] for r in stages]==["sent","received","started","completed"]
            assert {(r["target"],r["logical_id"],r["seq"]) for r in stages}=={(target,res["logical_id"],res["seq"])}
            group.add((res["logical_id"],res["seq"]))
            assert stages[-1]["data"]==res["data"]
            row,=query(lab.db,"SELECT source_domain,target,status,data FROM audit WHERE message_id=?",(mid,))
            assert row[:3]==("fan_order",target,"completed") and json.loads(row[3])==res["data"]
            expected[target.split(".")[0]].append({"target":target,"message_id":mid,"input":data})
        assert len(group)==1 and group.isdisjoint(logical)
        logical.update(group)
        evidence[variant]=v
    assert len(ids)==9 and len(logical)==3
    receipts=jsonl(lab.root/"fan-order-receipts.jsonl")
    assert len(receipts)==36 and {x["message_id"] for x in receipts}==ids
    for role,entries in expected.items():
        assert jsonl(lab.root/(role+"-entries.jsonl"))==entries
    return {"variants":evidence,"execution_count":9}
