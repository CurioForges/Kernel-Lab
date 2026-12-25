"""Public normal observer stop hook, actual subscription receipt, durable producer controls."""
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE={
    "id":"python_observer_stop_hook","title":"Python normal observer stop hook after authoritative unsubscribe",
    "families":["L07"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/observer_stop_hook_probe.py","oracles/ledger.py",
               "scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py"],
}

PREFIX="lab-stop-hook-observer-"
def run(lab):
    script=Path(__file__).resolve().parents[2]/"domains/python/observer_stop_hook_probe.py"
    for role,handler in (("subject","ready"),("peer","ready"),("producer","emit")):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(script),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        assert lab.ctl("attach","--spec",str(spec))[0]==0
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+"."+handler,"--json")[1].get("data",{}).get("count")==1,role+" route")
    def read(name):
        p=lab.root/name
        return wait_for(lambda:p.is_file() and json.loads(p.read_bytes()),name)
    sub={"status":"subscribed","target":"kernel.observer"}
    unsub={"status":"unsubscribed","target":"kernel.observer"}
    assert read("subject-start.json")==read("peer-start.json")==sub
    calls=[]
    def fire(label):
        r=require(lab.call("producer.emit","Emit",{"label":label}),"completed")
        assert r["data"]=={"marker":PREFIX+label}
        calls.append(r)
        return r
    def live(role,n):
        return wait_for(lambda: (rows if len(rows:=jsonl(lab.root/(role+"-live.jsonl")))>=n else None),role+" terminal observations")
    def messages(rows):return [r["details"]["marker"] for r in rows]
    fire("before")
    assert messages(live("subject",1))==messages(live("peer",1))==[PREFIX+"before"]
    (lab.root/"unsubscribe-gate").touch(exist_ok=False)
    assert read("unsubscribe-result.json")==unsub
    fire("unsubscribed")
    assert messages(live("peer",2))==[PREFIX+"before",PREFIX+"unsubscribed"]
    # Positive control shows subject alive while explicitly unsubscribed; no business example called.
    assert require(lab.call("subject.ready","Ready",{}),"completed")["data"]=={"ready":True}
    assert messages(jsonl(lab.root/"subject-live.jsonl"))==[PREFIX+"before"]
    (lab.root/"stop-gate").touch(exist_ok=False)
    close=read("close-proof.json")
    assert close["unsubscribe"]==unsub and close["attempt"]=={"status":"local_backpressure","data":{"submitted":False,"reason":"sdk closed"}},close
    assert close["after"]["local_backpressure"]==close["before"]["local_backpressure"]+1
    assert close["before"]["pending"]==close["after"]["pending"]==0
    wait_for(lambda:lab.ctl("handlers","--target","subject.ready","--json")[1].get("data",{}).get("count")==0,"closed subject route removed")
    fire("after-close")
    want=[PREFIX+x for x in ("before","unsubscribed","after-close")]
    assert messages(live("peer",3))==want
    assert messages(jsonl(lab.root/"subject-live.jsonl"))==want[:1]
    receipts=jsonl(lab.root/"subject-receipts.jsonl")
    assert [r["message_type"] for r in receipts]==["SubscribeObserver"]*4+["UnsubscribeObserver"]*4
    assert [r["status"] for r in receipts]==["sent","received","started","completed"]*2
    assert receipts[3]["data"]==sub and receipts[7]["data"]==unsub
    assert len({r["message_id"] for r in receipts[:4]})==len({r["message_id"] for r in receipts[4:]})==1
    assert receipts[0]["message_id"]!=receipts[4]["message_id"]
    assert [r["message_id"] for r in jsonl(lab.root/"peer-live.jsonl")]==[r["message_id"] for r in calls]
    assert [r["message_id"] for r in jsonl(lab.root/"subject-live.jsonl")]==[calls[0]["message_id"]]
    assert jsonl(lab.root/"executions.jsonl")==[{"id":r["message_id"],"marker":r["data"]["marker"]} for r in calls]
    for r in calls:
        assert query(lab.db,"SELECT target,status FROM audit WHERE message_id=?",(r["message_id"],))==[("producer.emit","completed")]
    lab.save(lab.root/"stop-proof.json",{"calls":calls,"close":close})
    return {"real_producer_calls":3,"subject_terminal_observations":1,"peer_terminal_observations":3,"unsubscribe":unsub,"closed_attempt_submitted":False}
