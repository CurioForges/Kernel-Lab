"""An allowed retry of wait_result consumes the same retained, already terminal ID."""
import hashlib
import os
import shutil
import json
from pathlib import Path
import subprocess
import sys

from oracles.ledger import hashlib
import os
import shutil
import jsonl, query
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.common import require
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.recovery_fixture import state

CASE = {
    "id":"node_wait_retry_known_result", "title":"Known Node SDK ID survives local wait timeout",
    "families":["L02"], "scope":"partial family sample", "platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/nodejs/wait_retry_known_probe.cjs",
               "domains/python/disconnect_probe.py","oracles/ledger.py",
               "scenarios/cases/source_disconnect.py","scenarios/cases/candidate_startup_rejections.py",
               "scenarios/common.py","scenarios/recovery_fixture.py","scenarios/cases/sdk_pair_routing.py"],
}

def run(lab):
    attach(lab,"target","finish","stable")
    sdk=Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert hashlib.sha256(sdk.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==FROZEN_NODE_SHA
    node=shutil.which("node"); assert node
    script = Path(__file__).resolve().parents[2]/"domains/nodejs/wait_retry_known_probe.cjs"
    spec = lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":node,"working_dir":str(lab.root),
                   "args":[str(script),str(sdk)],"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("source")
    eventually(lambda: route_count(lab,"source.once")==1,"source ready")
    proc=subprocess.Popen([str(lab.args.kernel),*lab.call_args("source.once","Once",{})],
                          cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    def read(name):
        p=lab.root/name
        return eventually(lambda:p.is_file() and json.loads(p.read_bytes()),name)
    try:
        t=read("timed-out.json")
        mid=t["id"]
        assert t["outcome"]=="timeout" and [r["status"] for r in t["receipts"]]==["sent","received","started"]
        assert {r["id"] for r in t["receipts"]}=={mid}
        assert t["stats"]["results"]==t["baseline"]["results"]+1
        in_flight=state(lab.db,mid)
        assert [row[0] for row in in_flight["live"]]==["started"] and len(in_flight["outbox"])==1 and not in_flight["audit"]
        assert not (lab.root/"release-worker").exists() and not (lab.root/"target-stable-effect.jsonl").exists()
        assert proc.poll() is None and jsonl(lab.root/"target-stable-entered.jsonl")==[{"message_id":mid}]
        lab.save(lab.root/"before-release.json",in_flight)
        (lab.root/"release-worker").touch(exist_ok=False)
        retained=read("terminal-not-consumed.json")
        completed=state(lab.db,mid)
        assert not completed["live"] and not completed["outbox"]
        audit,=completed["audit"]
        assert audit[0]=="completed" and json.loads(audit[1])=={"effect":"done"}
        assert retained["id"]==mid and retained["receipts"][:-1]==t["receipts"]
        assert retained["receipts"][-1]=={"id":mid,"status":"completed","data":{"effect":"done"}}
        assert retained["stats"]["results"]==t["stats"]["results"] and proc.poll() is None
        assert not (lab.root/"retry-known-id").exists()
        lab.save(lab.root/"before-retry.json",completed)
        (lab.root/"retry-known-id").touch(exist_ok=False)
        out,err=proc.communicate(timeout=10)
        assert proc.returncode==0,(out,err)
        outer=json.loads(out)
        result=require((proc.returncode,outer),"completed")["data"]
        assert result==read("retried.json")
        assert result["id"]==result["result"]["message_id"]==mid
        assert result["result"]["status"]=="completed" and result["result"]["data"]=={"effect":"done"}
        assert result["receipts"]==retained["receipts"]
        assert result["stats"]["results"]==t["baseline"]["results"]
        assert state(lab.db,mid)==completed
        assert jsonl(lab.root/"target-stable-entered.jsonl")==jsonl(lab.root/"target-stable-effect.jsonl")==[{"message_id":mid}]
        assert query(lab.db,"SELECT message_id,status FROM audit WHERE target='target.finish'")==[(mid,"completed")]
        lab.save(lab.root/"outer-receipt.json",outer)
        return {"known_id":mid,"timed_out_then_retrieved":True,"target_exec_count":1,"result_slots":[t["baseline"]["results"],t["stats"]["results"],retained["stats"]["results"],result["stats"]["results"]]}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=5)
