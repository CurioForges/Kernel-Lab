"""No success stage receipt when its isolated durable UPDATE is aborted."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from oracles.ledger import executions, jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {"id":"durable_stage_negative_witness","title":"Actual sender receipts after failed Received or Started UPDATE",
        "families":["D04"],"scope":"partial family sample","platforms":["linux","windows"],
        "sources":["controller/lab.py","domains/python/probe.py","domains/python/durable_stage_negative_probe.py",
                   "oracles/ledger.py","scenarios/cases/delivery_policy_trajectories.py","scenarios/common.py","scenarios/recovery_fixture.py"]}

def run(lab):
    lab.attach("worker0")
    script = Path(__file__).resolve().parents[2] / "domains/python/durable_stage_negative_probe.py"
    spec = lab.root / "source.json"
    lab.save(spec,{"domain_id":"source","command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(script)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.drive","--json")[1].get("data",{}).get("count")==1,"source ready")
    def receipts(mid):
        return [r for r in jsonl(lab.root/"source-receipt.jsonl") if r["message_id"]==mid]
    def call(label):
        outer=require(lab.call("source.drive","Drive",{"id":label}),"completed")
        payload=outer["data"]
        rows=wait_for(lambda: (rs if (rs:=receipts(payload["id"])) and rs[-1]["status"] in ("completed","execution_failed") else None),label+" sender terminal callback")
        if payload["wait_error"] is not None:
            assert payload["result"] is None
            inner=rows[-1]
            assert payload["wait_error"]=={k:inner[k] for k in ("status","data","message_id")}
        else:
            inner=payload["result"]
            assert inner["status"]=="completed"
        assert payload["id"]==inner["message_id"]
        assert all((r["message_id"],r["logical_id"],r["seq"],r["target"])==(inner["message_id"],inner["logical_id"],rows[0]["seq"],"worker0.echo") for r in rows)
        assert rows[-1]["status"]==inner["status"] and rows[-1]["data"]==inner["data"]
        return outer,inner,rows
    checked=[]
    def control(label):
        outer,inner,rows=call(label)
        assert inner["status"]=="completed" and inner["data"]["id"]==label
        assert [r["status"] for r in rows]==["sent","received","started","completed"]
        assert query(lab.db,"SELECT status FROM audit WHERE message_id=?",(inner["message_id"],))==[("completed",)]
        return {"outer":outer,"inner":inner,"rows":rows}
    controls=[control("stage-negative-before")]
    for phase,prev,stages in (("received","sent",["sent","execution_failed"]),
                             ("started","received",["sent","received","execution_failed"])):
        marker="lab_sender_"+phase+"_abort"
        label="stage-negative-"+phase
        with closing(sqlite3.connect(lab.db,timeout=5)) as conn:
            conn.execute(f"CREATE TRIGGER {marker} BEFORE UPDATE OF status ON messages "
                         f"WHEN OLD.target='worker0.echo' AND OLD.status='{prev}' AND NEW.status='{phase}' "
                         f"BEGIN SELECT RAISE(ABORT,'{marker}'); END")
            conn.commit()
            try:
                outer,inner,rows=call(label)
                mid=inner["message_id"]; data=inner["data"]
                assert inner["status"]=="execution_failed" and [r["status"] for r in rows]==stages
                assert data["error"]=="kernel_persistence_failed" and data["persisted"] is False
                assert data["previous_status"]==phase and marker in data["reason"] and data["execution_outcome"]=="unknown"
                cut=state(lab.db,mid); snap=rows[-1]["snapshot"]
                live,=snap["live"]; delivery,=snap["outbox"]
                assert live==[inner["logical_id"],mid,rows[0]["seq"],"source","worker0.echo","durable",prev]
                assert delivery[0]==mid and mid in delivery[1] and not snap["audit"]
                assert [x[0] for x in cut["live"]]==[prev] and not cut["audit"] and len(cut["outbox"])==1
                lab.save(lab.root/(phase+"-negative-cut.json"),{"outer":outer,"inner":inner,"rows":rows,"ledger":cut})
            finally:
                conn.execute(f"DROP TRIGGER {marker}")
                conn.commit()
        controls.append(control("stage-negative-after-"+phase))
        seen=[row for row in executions(lab.root) if row["id"]==label]
        assert len(seen)==1 and seen[0]["message_id"]==mid
        assert receipts(mid)==rows and state(lab.db,mid)==cut
        checked.append({"phase":phase,"id":mid,"stages":stages,"persisted_status":prev,"actual_entry":seen[0]})
    assert len({r["id"] for r in checked} | {c["inner"]["message_id"] for c in controls})==5
    final=snapshot(lab.db)
    assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==2 and not final["duplicate_terminal"]
    lab.save(lab.root/"negative-controls.json",controls)
    return {"phase_failures":checked,"source_callbacks":True,"failed_stage_receipt_absent":True,"restarted":False}
