"""One ephemeral record exits while the ordinary sibling remains Started until released."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl,query,snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE={"id":"sdk_mixed_sibling_lifecycle","title":"Completed ephemeral child releases active record while durable sibling remains",
      "families":["C05"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/sdk_mixed_sibling_lifecycle_probe.py","oracles/ledger.py",
                 "scenarios/cases/delivery_policy_trajectories.py","scenarios/common.py"]}

def run(lab):
    probe=Path(__file__).resolve().parents[2]/"domains/python/sdk_mixed_sibling_lifecycle_probe.py"
    for role,handler in (("hold_receiver","work"),("hold_source","drive")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),"args":[str(probe),role],
                       "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,r=lab.ctl("attach","--spec",str(spec))
        assert rc==0,r
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1].get("data",{}).get("count")==1,role+" Ready")
    with ThreadPoolExecutor(max_workers=1) as pool:
        outer=pool.submit(lab.call,"hold_source.drive","Drive",{})
        try:
            def checkpoint():
                try:
                    rows=jsonl(lab.root/"checkpoint.jsonl")
                    return rows if rows else None
                except ValueError:
                    return None
            check,=wait_for(checkpoint,"ephemeral terminal and second runtime read while held",8)
            e,d=check["ids"]
            assert len({e,d,check["probe"]["message_id"]})==3
            assert check["ephemeral"]["message_id"]==e and check["ephemeral"]["status"]=="completed"
            assert check["probe"]["status"]=="completed"
            assert check["probe"]["data"]["domain"]["domain_id"]=="hold_receiver"
            assert check["probe"]["data"]["ledger"]["ephemeral_inflight"]==1,check
            assert check["probe"]["data"]["ledger"]["durable_records"]==2,check
            assert (lab.root/"held").exists() and not (lab.root/"release").exists() and not outer.done()
            assert jsonl(lab.root/"entered.jsonl")==[{"message_id":d,"result":{"marker":"held-sibling","domain":"hold_receiver"}}]
            assert not jsonl(lab.root/"effect.jsonl")
            live=query(lab.db,"SELECT message_id,status,logical_id FROM messages WHERE message_id=?",(d,))
            assert len(live)==1 and live[0][0:2]==(d,"started"),live
            assert query(lab.db,"SELECT message_id FROM messages WHERE message_id=?",(e,))==[]
            assert query(lab.db,"SELECT message_id FROM audit WHERE message_id IN (?,?)",(e,d))==[]
            stages=jsonl(lab.root/"stages.jsonl")
            e_rows=[r for r in stages if r["message_id"]==e]
            d_rows=[r for r in stages if r["message_id"]==d]
            assert [r["status"] for r in e_rows]==["sent","received","started","completed"]
            assert [r["status"] for r in d_rows]==["sent","received","started"]
            assert {r["policy"] for r in e_rows}=={"ephemeral"} and {r["policy"] for r in d_rows}=={"durable"}
            assert len({(r["logical_id"],r["seq"]) for r in e_rows+d_rows})==1
            assert live[0][2]==d_rows[0]["logical_id"]
            lab.save(lab.root/"held-proof.json",{"terminal":check,"durable_live":live,"effect_present":False,"release_present":False,
                                                "ephemeral_active_snapshot":check["probe"]["data"]["ledger"]["ephemeral_inflight"]})
        finally:
            (lab.root/"release").touch()
        result=require(outer.result(timeout=15),"completed")
    data=result["data"]
    assert data["ids"]==[e,d] and data["ephemeral"]==check["ephemeral"] and data["probe"]==check["probe"]
    assert data["durable"]["message_id"]==d and data["durable"]["status"]=="completed"
    assert data["durable"]["data"]=={"marker":"held-sibling","domain":"hold_receiver"}
    assert jsonl(lab.root/"effect.jsonl")==jsonl(lab.root/"entered.jsonl")
    trace=jsonl(lab.root/"stages.jsonl")
    assert [r["status"] for r in trace if r["message_id"]==d]==["sent","received","started","completed"]
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit")
    assert len(audit)==2 and {r[0] for r in audit}=={d,result["message_id"]}
    row=next(r for r in audit if r[0]==d)
    assert row[1:3]==("hold_receiver.work","completed") and json.loads(row[3])==data["durable"]["data"]
    snap=snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0 and not snap["duplicate_terminal"]
    return {"held_child":d,"finished_ephemeral":e,"probe":check["probe"]["message_id"],"active_ephemeral_probe_only":True,
            "durable_preserved":True,"ordinary_effects":1}
