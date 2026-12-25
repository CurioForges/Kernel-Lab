"""Exercise the explicit, documented registry message without constructing raw frames."""
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require
from scenarios.message_contract_fixture import attach
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE={"id":"registry_protocol_request_projection","title":"Explicit QueryHandlers protocol request returns documented projections",
      "families":["B09"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/message_contract_probe.py","domains/python/registry_protocol_probe.py",
                 "oracles/ledger.py","scenarios/common.py","scenarios/message_contract_fixture.py",
                 "scenarios/cases/delivery_policy_trajectories.py"]}

def run(lab):
    attach(lab,"provider","incoming")
    fixture=Path(__file__).resolve().parents[2]/"domains/python/registry_protocol_probe.py"
    spec=lab.root/"protocol-observer.json"
    lab.save(spec,{"domain_id":"observer","command":sys.executable,"working_dir":str(lab.root),
              "args":[str(fixture),"observer",str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("observer")
    wait_for(lambda:lab.ctl("handlers","--target","observer.inspect","--json")[1].get("data",{}).get("count"),
             "protocol observer route")
    target="provider.incoming"
    params_list=[{"target":target}, {"target":target,"view":"directory","scope":"business"},
                 {"target":"kernel.storage","view":"directory","scope":"builtin"}]
    outer=[]
    controls=[]
    for params in params_list:
        r=require(lab.call("observer.inspect","Inspect",params),"completed")
        outer.append(r)
        record=r["data"]
        assert record["outer_id"]==r["message_id"] and record["params"]==params
        reply=record["receipt"]
        assert (reply["target"],reply["message_type"],reply["status"],reply["policy"])==(
            "kernel.registry","QueryHandlers","completed","ephemeral")
        assert reply["data"]==record["helper"]
        cliargs=["handlers","--json","--target",params["target"]]
        for key in ("view","scope"):
            if key in params:cliargs.extend(["--"+key,params[key]])
        rc,control=lab.ctl(*cliargs)
        assert rc==0
        assert control["data"]==reply["data"]
        controls.append(control["data"])
        for listing in (reply["data"],control["data"]):
            assert set(listing)=={"count","description","routes","handlers"}
            assert listing["count"]==1 and listing["routes"]==[params["target"]] and len(listing["handlers"])==1
        assert not query(lab.db,"select status from audit where message_id=?",(reply["message_id"],))
    full,directory,builtin=[r["handlers"][0] for r in controls]
    common={"description","domain","handler","target","status","instance_id"}
    assert set(full)==common|{"contract"}
    assert set(directory)==common|{"kind","version","message_types"} and directory["kind"]=="business"
    assert all(full[k]==directory[k] for k in common)
    assert (full["domain"],full["handler"],full["target"],full["status"])==("provider","incoming",target,"active")
    assert full["instance_id"]>0
    assert set(full["contract"])=={"name","purpose","version","messages"}
    assert full["contract"]["name"]=="incoming" and full["contract"]["version"]==directory["version"]==1
    msgs=full["contract"]["messages"]
    assert [x["message_type"] for x in msgs]==directory["message_types"]==["Object","Primitive","Null"]
    assert [x["example"]["data"] for x in msgs]==[{"value":None},42,None]
    assert (builtin["target"],builtin["domain"],builtin["kind"])==("kernel.storage","kernel","builtin")
    assert "instance_id" not in builtin and "status" not in builtin and "contract" not in builtin
    assert {"StorageInsert","StorageQuery","StorageDelete"} <= set(builtin["message_types"])
    assert set(builtin) <= {"description","domain","handler","target","kind","version","message_types","frame_types",
                           "caller_defined_message_types","accepts_other_message_types"}
    assert jsonl(lab.root/"registry-protocol-requests.jsonl")==[x["data"] for x in outer]
    assert not jsonl(lab.root/"entered.jsonl"),"discovering a contract executed an example"
    business=require(lab.call(target,"Primitive",17),"completed")
    assert business["data"]=={"echo":17}
    assert jsonl(lab.root/"entered.jsonl")==[{"id":business["message_id"],"type":"Primitive","value":17}]
    audits=query(lab.db,"select message_id,target,status,data from audit order by id")
    assert [(a,b,c,json.loads(d)) for a,b,c,d in audits]==[(r["message_id"],r["target"],r["status"],r["data"]) for r in [*outer,business]]
    assert len({r["data"]["receipt"]["message_id"] for r in outer})==3
    snap=snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0 and not snap["duplicate_terminal"]
    lab.save(lab.root/"registry-projection-witness.json",{"outer":outer,"controls":controls,"business":business,"audit":audits})
    return {"direct_protocol_requests":3,"projection_parity":True,"actual_business_entries":1,"raw_transport_bypassed":False}

