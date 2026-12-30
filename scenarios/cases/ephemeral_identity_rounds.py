"""Three small sequential batches; the same live source and runtime query throughout."""
import sys,json
from pathlib import Path
from oracles.ledger import jsonl,query,snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
CASE={"id":"ephemeral_identity_rounds","title":"Ephemeral identity counts return to the same live baseline after ordinary rounds",
      "families":["C12"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/ephemeral_identity_rounds_probe.py","oracles/ledger.py",
                 "scenarios/cases/delivery_policy_trajectories.py","scenarios/common.py"]}
def run(lab):
    probe=Path(__file__).resolve().parents[2]/"domains/python/ephemeral_identity_rounds_probe.py"
    for role,handler in (("ephemeral_worker","work"),("ephemeral_source","drive")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),"args":[str(probe),role],
                       "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,r=lab.ctl("attach","--spec",str(spec))
        assert rc==0,r
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1].get("data",{}).get("count")==1,role+" Ready")
    outer=require(lab.call("ephemeral_source.drive","Drive",{}),"completed")
    data=outer["data"]
    lab.save(lab.root/"observed-rounds.json",outer)
    assert len(data["snapshots"])==4 and len(data["results"])==12
    keys=("resident_records","durable_records","volatile_records","ephemeral_inflight","submissions","logical_groups","child_links")
    samples=[{k:r["data"]["ledger"][k] for k in keys} for r in data["snapshots"]]
    assert all(r["status"]=="completed" and r["data"]["domain"]["domain_id"]=="ephemeral_worker" for r in data["snapshots"])
    assert samples[0]["ephemeral_inflight"]==1 and all(s==samples[0] for s in samples),samples
    effects=jsonl(lab.root/"effects.jsonl")
    assert effects==[{"id":r["id"],"marker":r["marker"]} for r in data["results"]]
    ids=[r["id"] for r in data["results"]]+[r["message_id"] for r in data["snapshots"]]
    assert len(set(ids))==16
    trace=jsonl(lab.root/"stages.jsonl")
    assert len(trace)==64
    for rec in data["results"]:
        assert rec["receipt"]["message_id"]==rec["id"] and rec["receipt"]["status"]=="completed" and rec["receipt"]["data"]=={"marker":rec["marker"]}
    for mid in ids:
        stages=[r for r in trace if r["message_id"]==mid]
        assert [r["status"] for r in stages]==["sent","received","started","completed"]
        assert {r["policy"] for r in stages}=={"ephemeral"}
        assert len({(r["logical_id"],r["seq"]) for r in stages})==1
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit")
    assert len(audit)==1 and audit[0][:3]==(outer["message_id"],"ephemeral_source.drive","completed") and json.loads(audit[0][3])==data
    snap=snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0
    return {"round_sizes":[3,4,5],"counter_samples":samples,"effects":12,"public_receipts":16}
