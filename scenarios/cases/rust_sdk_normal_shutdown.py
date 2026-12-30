"""Normal Rust SDK shutdown rejects new send and request; real peer and audit controls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "rust_sdk_normal_shutdown", "title": "Rust SDK send and request reject after normal shutdown",
    "families": ["L05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/rust_sdk_shutdown_probe.rs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    binary=Path(os.environ["LAB_RUST_SHUTDOWN_PROBE"]).resolve(strict=True)
    digest=hashlib.sha256(binary.read_bytes()).hexdigest()
    assert digest==os.environ["LAB_RUST_SHUTDOWN_SHA256"]
    for role in ("target","subject"):
        path=lab.root/(role+".json")
        lab.save(path,{"domain_id":role,"command":str(binary),"working_dir":str(lab.root),
                       "args":[role,str(lab.root)],"auto_restart":False})
        code,reply=lab.ctl("attach","--spec",str(path));assert code==0,reply
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+".echo","--json")[1].get("data",{}).get("count"),role+" registered")
    def read(path):
        return wait_for(lambda:path.is_file() and json.loads(path.read_text(encoding="utf-8")),path.name)
    initial=read(lab.root/"before.json")
    assert initial["status"]=="completed" and initial["data"]=={"token":"before"}
    (lab.root/"normal-shutdown").touch(exist_ok=False)
    ended=read(lab.root/"after.json")
    assert ended["attempts"]==[{"method":m,"status":"local_backpressure","data":{"submitted":False,"reason":"sdk closed or not connected"},"message_id":None} for m in ("send","request")],ended
    assert ended["after"]["local_backpressure"]-ended["before"]["local_backpressure"]==2,ended
    assert not ended["before"]["transport_closed"] and not ended["after"]["transport_closed"]
    assert ended["after"]["dropped_frames"]-ended["before"]["dropped_frames"]==2
    for k in ("pending","results"):
        assert ended["before"][k]==ended["after"][k]==0,ended
    wait_for(lambda:lab.ctl("handlers","--target","subject.echo","--json")[1].get("data",{}).get("count")==0,"subject route removed")
    tail=require(lab.call("target.echo","EchoShutdown",{"token":"after"}),"completed")
    seen=jsonl(lab.root/"shutdown-target.jsonl")
    assert seen==[{"id":r["message_id"],"token":t} for r,t in ((initial,"before"),(tail,"after"))],seen
    audit=query(lab.db,"SELECT message_id,source_domain,status,data FROM audit WHERE message_type='EchoShutdown'")
    assert {(mid,status,json.loads(data)["token"]) for mid,_,status,data in audit}=={(r["id"],"completed",r["token"]) for r in seen} and len(audit)==2,audit
    assert {src for mid,src,_,_ in audit if mid==initial["message_id"]}=={"subject"}
    assert not query(lab.db,"SELECT message_id FROM messages WHERE message_type='EchoShutdown'")
    return {"explicit_local_rejections":["send","request"],"target_entries":2,"audited_controls":2,"additional_result_slots":0,"rust_probe_sha256":digest}

