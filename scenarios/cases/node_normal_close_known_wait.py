"""Observe the real Node SDK waiter ending on ordinary SDK close, not a peer terminal."""
import hashlib,json,os,shutil,time
from pathlib import Path
from oracles.ledger import jsonl,query
from scenarios.common import require
from scenarios.cases.source_disconnect import attach,eventually,route_count
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.recovery_fixture import state

CASE={"id":"node_normal_close_known_wait","title":"Node normal SDK close terminates a known-ID waiter",
      "families":["L05"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/nodejs/normal_close_known_wait.cjs",
                 "domains/python/disconnect_probe.py","oracles/ledger.py","scenarios/common.py",
                 "scenarios/cases/source_disconnect.py","scenarios/cases/candidate_startup_rejections.py",
                 "scenarios/cases/sdk_pair_routing.py","scenarios/recovery_fixture.py"]}

def run(lab):
    target_pid=attach(lab,"target","finish","stable")
    sdk=Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert hashlib.sha256(sdk.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==FROZEN_NODE_SHA
    node=shutil.which("node")
    assert node
    script=Path(__file__).resolve().parents[2]/"domains/nodejs/normal_close_known_wait.cjs"
    spec=lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":node,"working_dir":str(lab.root),
                   "args":[str(script),str(sdk)],"auto_restart":False})
    rc,out=lab.ctl("attach","--spec",str(spec))
    assert rc==0,out
    source_pid=out["data"]["pid"]
    lab.names.add("source")
    eventually(lambda:route_count(lab,"source.submit")==1,"source ready")
    r=require(lab.call("source.submit","Submit",{}),"completed")
    mid=r["data"]["id"]
    def read(n):
        p=lab.root/n
        return eventually(lambda:p.is_file() and json.loads(p.read_bytes()),n,limit=5)
    entered=read("wait-entered.json")
    assert entered["id"]==mid and entered["stats"]["results"]>=1
    eventually(lambda:[row[0] for row in state(lab.db,mid)["live"]]==["started"],"known ID Started")
    started=read("started-receipts.json")
    assert [x["status"] for x in started]==["sent","received","started"] and all(x["id"]==mid for x in started)
    before=state(lab.db,mid)
    assert not before["audit"] and len(before["outbox"])==1
    assert jsonl(lab.root/"target-stable-entered.jsonl")==[{"message_id":mid}]
    assert not (lab.root/"target-stable-effect.jsonl").exists()
    assert not (lab.root/"wait-ended.json").exists() and has_running_pid(source_pid)
    lab.save(lab.root/"before-close.json",{"state":before,"source_pid":source_pid,"target_pid":target_pid,"submit":r})
    t=time.monotonic()
    (lab.root/"go-close").touch(exist_ok=False)
    request=read("close-request.json")
    assert request["id"]==mid and [x["status"] for x in request["receipts"]]==["sent","received","started"]
    assert all(x["id"]==mid for x in request["receipts"])
    eventually(lambda:not has_running_pid(source_pid) and route_count(lab,"source.submit")==0,"source exit following close",limit=5)
    elapsed=time.monotonic()-t
    def optional(n):
        p=lab.root/n
        return json.loads(p.read_bytes()) if p.is_file() else None
    callback=optional("on-close-entered.json")
    ended=optional("wait-ended.json")
    close=optional("normal-close-ended.json")
    lab.save(lab.root/"close-observation.json",{"callback":callback,"wait_ended":ended,"normal_close_ended":close,
                  "source_exited":True,"elapsed_s":elapsed,"declared_deadline_s":5})
    lab.names.discard("source")
    still=state(lab.db,mid)
    assert [x[0] for x in still["live"]]==["started"] and not still["audit"]
    assert has_running_pid(target_pid) and not (lab.root/"target-stable-effect.jsonl").exists()
    lab.save(lab.root/"after-close.json",{"state":still,"source_exited":True,"elapsed_s":elapsed})
    (lab.root/"release-worker").touch(exist_ok=False)
    rows=eventually(lambda:state(lab.db,mid)["audit"],"peer completes independently")
    assert len(rows)==1 and rows[0][0]=="completed" and json.loads(rows[0][1])=={"effect":"done"}
    after=state(lab.db,mid)
    assert not after["live"] and not after["outbox"]
    assert jsonl(lab.root/"target-stable-effect.jsonl")==[{"message_id":mid}]
    tail=require(lab.call("target.finish","Finish",{}),"completed")
    assert tail["data"]=={"effect":"done"}
    assert jsonl(lab.root/"target-stable-effect.jsonl")==[{"message_id":mid},{"message_id":tail["message_id"]}]
    assert query(lab.db,"SELECT status FROM audit WHERE message_id=?",(tail["message_id"],))==[("completed",)]
    lab.save(lab.root/"peer-authority.json",{"child":mid,"state":after,"control":tail})
    assert elapsed<=5 and callback is not None and ended is not None and close=={"ended":True}, "known-ID waiter did not report an outcome before source exit after SDK shutdown request"
    assert ended["receipts"]==request["receipts"]
    assert ended["result"]["status"]=="transport_closed" and ended["result"]["data"]["submitted"] is True
    assert 0<=int(ended["ns"])-int(request["ns"])<=5_000_000_000
    return {"wait":"transport_closed","known_id":mid,"close_s":elapsed,"peer_terminal":"completed","control":tail["message_id"]}


