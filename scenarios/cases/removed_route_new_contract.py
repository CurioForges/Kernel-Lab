"""A new-generation request shape cannot revive a removed ordinary route."""
from pathlib import Path
import sys,json
from oracles.ledger import jsonl
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE={"id":"removed_route_new_contract","title":"Removed route refuses the new published request shape after cutover",
      "families":["J03"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/cutover_routes_probe.py","oracles/ledger.py",
                 "scenarios/cases/rolling_generation_contracts.py","scenarios/common.py","scenarios/recovery_fixture.py"]}

def run(lab):
    fixture=Path(__file__).resolve().parents[2]/"domains/python/cutover_routes_probe.py"
    def spec(gen):
        path=lab.root/f"{gen}.json"
        lab.save(path,{"domain_id":"worker","command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(fixture),gen,str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        return str(path)
    def directory():
        rc,r=lab.ctl("handlers","--domain","worker","--view","full","--json")
        assert rc==0 and r["ok"],r
        return r["data"]
    assert lab.ctl("attach","--spec",spec("old"))[0]==0
    lab.names.add("worker")
    wait_for(lambda:directory()["count"]==2,"old ordinary routes ready")
    old=directory()
    old_by={r["target"]:r for r in old["handlers"]}
    assert set(old_by)=={"worker.retire","worker.work"}
    assert old_by["worker.retire"]["contract"]["messages"][0]["data_schema"]["required"]==["legacy"]
    expected=[]
    ids=set()
    def call(target,payload,status,gen=None):
        r=require(lab.call(target,"Work",payload),status)
        mid=r["message_id"];assert mid not in ids;ids.add(mid)
        if gen:
            value=next(iter(payload.values()))
            assert r["data"]=={f"{gen}_result":value}
            expected.append([mid,gen,target.split(".")[-1],value])
        else:
            assert r["data"]["error"]=="target_not_found_or_inactive"
        s=state(lab.db,mid)
        assert not s["live"] and not s["outbox"]
        assert [(x[0],json.loads(x[1])) for x in s["audit"]]==[(status,r["data"])]
        return r
    first=call("worker.retire",{"legacy":"old-control"},"completed","old")
    assert lab.ctl("update","worker","--spec",spec("new"))[0]==0
    fresh=directory()
    new_by={r["target"]:r for r in fresh["handlers"]}
    assert set(new_by)=={"worker.arrive","worker.work"}
    assert all(r["instance_id"]!=old_by["worker.retire"]["instance_id"] for r in new_by.values())
    message,=new_by["worker.work"]["contract"]["messages"]
    assert message["data_schema"]["required"]==["current"]
    payload={"current":"new-shape"}
    refused=call("worker.retire",payload,"target_invalid")
    allowed=call("worker.work",payload,"completed","new")
    assert directory()==fresh
    assert jsonl(lab.root/"route-effects.jsonl")==expected
    lab.save(lab.root/"removed-new-shape.json",{"old":old,"fresh":fresh,"first":first,"refused":refused,"allowed":allowed})
    return {"calls":len(ids),"effects":len(expected),"removed_target":"worker.retire","fresh_schema_field":"current"}
