"""Verify the SDK request operation for each ordinary successful delivery policy."""
import json
import sys
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "delivery_request_policy", "title": "Public request result and independently executed identity for each policy",
    "families": ["C01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/delivery_request_policy_probe.py",
                "oracles/ledger.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"],
}

def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/delivery_request_policy_probe.py"
    for role, handler in (("target","work"),("source","drive")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(script),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0,reply
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1]
                 .get("data",{}).get("count")==1, role+" Ready")

    checks={}
    for kind in ("Durable","Volatile","Ephemeral"):
        expected={"marker":kind+"-request","kind":kind}
        outer=require(lab.call("source.drive","Drive",{"kind":kind}),"completed")
        result=outer["data"]
        mid=result["message_id"]
        assert result["status"]=="completed" and result["data"]==expected
        def observations():
            try:
                events=[r for r in jsonl(lab.root/"observed.jsonl") if r["message_id"]==mid]
            except ValueError:
                return None
            return events if any(e["status"]=="completed" for e in events) else None
        seen=wait_for(observations,kind+" observed")
        assert [r["status"] for r in seen]==["sent","received","started","completed"], seen
        assert all(r["target"]=="target.work" for r in seen)
        assert len({r["logical_id"] for r in seen})==len({r["seq"] for r in seen})==1
        assert seen[-1]["logical_id"] and seen[-1]["seq"]>0 and seen[-1]["data"]==expected
        audit=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(mid,))
        if kind=="Durable":
            assert len(audit)==1 and audit[0][:2]==("target.work","completed") and json.loads(audit[0][2])==expected
        else:
            assert not audit
        checks[kind]={"message_id":mid,"outer_id":outer["message_id"],"logical_id":seen[-1]["logical_id"],
                      "target":"target.work","result":expected,"audit":bool(audit)}
    ids={x["message_id"] for x in checks.values()}
    assert len(ids)==3
    assert jsonl(lab.root/"executed.jsonl")==[{"message_id":x["message_id"],"result":x["result"]} for x in checks.values()]
    returns=jsonl(lab.root/"returned.jsonl")
    assert [r["kind"] for r in returns]==list(checks)
    assert all(r["receipt"]["message_id"]==checks[r["kind"]]["message_id"] and
               r["receipt"]["data"]==checks[r["kind"]]["result"] for r in returns)
    assert len(jsonl(lab.root/"observed.jsonl"))==12
    ledger=snapshot(lab.db)
    assert ledger["integrity"]==[("ok",)] and not ledger["duplicate_terminal"] and ledger["live"]==ledger["outbox"]==0
    return {"requests":checks,"independent_executions":3}
