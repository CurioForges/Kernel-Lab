"""Retain the actual return value of a public on_start log subscription."""
import sys
import json
import time
from pathlib import Path
from oracles.ledger import jsonl, query
from scenarios.common import require

CASE={
    "id":"python_log_start_hook","title":"Python on_start log subscription return and real log delivery",
    "families":["L07"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/log_start_hook_probe.py",
               "oracles/ledger.py","scenarios/common.py"],
}
PREFIX="lab-start-hook-log-"

def wait_for(fn):
    end=time.monotonic()+10
    while time.monotonic()<end:
        try:
            if result:=fn():
                return result
        except (ValueError, FileNotFoundError):
            pass
        time.sleep(.04)
    raise AssertionError("startup hook checkpoint missing")

def run(lab):
    fixture=Path(__file__).resolve().parents[2]/"domains/python/log_start_hook_probe.py"
    for role,handler in (("loghook","ready"),("logproducer","emit")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(fixture),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0,reply
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1].get("data",{}).get("count")==1)
    result=wait_for(lambda:json.loads((lab.root/"hook-start-result.json").read_bytes()))
    assert result["status"]=="subscribed" and result["target"]=="kernel.logger",result
    receipts=wait_for(lambda:jsonl(lab.root/"hook-receipts.jsonl"))
    assert [r["status"] for r in receipts]==["sent","received","started","completed"],receipts
    assert len({r["message_id"] for r in receipts})==1
    assert not (lab.root/"hook-executions.jsonl").exists()
    calls=[]
    for label in ("first","second"):
        r=require(lab.call("logproducer.emit","Emit",{"label":label}),"completed")
        assert r["data"]=={"marker":PREFIX+label}
        calls.append(r)
    live=wait_for(lambda:(r if len(r:=jsonl(lab.root/"hook-live.jsonl"))>=2 else None))
    disk=wait_for(lambda:(r if len(r:=query(lab.db,"SELECT message,source_domain,level,layer FROM hub_logs WHERE message LIKE ? ORDER BY id",(PREFIX+"%",)))>=2 else None))
    want=[(PREFIX+label,"logproducer","INFO","DOMAIN") for label in ("first","second")]
    assert [(r["message"],r["source_domain"],r["level"],r["layer"]) for r in live]==disk==want
    assert jsonl(lab.root/"hook-executions.jsonl")==[{"id":r["message_id"],"marker":r["data"]["marker"]} for r in calls]
    for r in calls:
        assert query(lab.db,"SELECT target,status FROM audit WHERE message_id=?",(r["message_id"],))==[("logproducer.emit","completed")]
    lab.save(lab.root/"hook-proof.json",{"subscription":result,"calls":calls,"logs":disk})
    return {"startup_subscription":result,"real_log_rows":2,"real_business_calls":2}
