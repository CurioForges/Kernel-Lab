"""Ordinary public Node shutdown during a real initial send wait, before any ID."""
from contextlib import closing
import hashlib,json,os,shutil,sqlite3,time
from pathlib import Path
from oracles.ledger import executions,query,snapshot
from scenarios.common import require
from scenarios.cases.source_disconnect import eventually,route_count
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.cases.main_writer_lock_control import competing_writer

CASE={"id":"node_normal_close_unbound_wait","title":"Node normal SDK close terminates an unbound initial-send waiter",
"families":["L05","L02"],"scope":"partial family sample","platforms":["windows","linux"],
"sources":["controller/lab.py","domains/nodejs/normal_close_unbound_wait.cjs","domains/python/probe.py","oracles/ledger.py","scenarios/common.py","scenarios/cases/source_disconnect.py","scenarios/cases/candidate_startup_rejections.py","scenarios/cases/sdk_pair_routing.py","scenarios/cases/main_writer_lock_control.py"]}

def run(lab):
    lab.attach("worker0")
    sdk=Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert hashlib.sha256(sdk.read_bytes()).hexdigest()==FROZEN_NODE_SHA
    script=Path(__file__).resolve().parents[2]/"domains/nodejs/normal_close_unbound_wait.cjs"
    spec=lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":shutil.which("node"),"working_dir":str(lab.root),"args":[str(script),str(sdk)],"auto_restart":False})
    rc,out=lab.ctl("attach","--spec",str(spec));assert rc==0,out
    source_pid=out["data"]["pid"];lab.names.add("source")
    eventually(lambda:route_count(lab,"source.ready")==1,"source ready")
    ready=require(lab.call("source.ready","Ready",{}),"completed")
    before=require(lab.echo("unbound-control-before"),"completed")
    def optional(name):
        p=lab.root/name
        return json.loads(p.read_bytes()) if p.is_file() else None
    def counts():return [query(lab.db,"SELECT count(*) FROM "+t)[0][0] for t in ("messages","kernel_outbox")]
    assert counts()==[0,0]
    with closing(sqlite3.connect(lab.db,timeout=5,isolation_level=None)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            assert competing_writer(lab.db,True)=="SQLITE_BUSY"
            (lab.root/"go-send").touch(exist_ok=False)
            pending=eventually(lambda:optional("pending.json"),"unbound waiter entered",limit=3)
            assert pending["stats"]["pending"]==1 and pending["receipts"]==[] and counts()==[0,0]
            assert [r["id"] for r in executions(lab.root)]==["unbound-control-before"]
            started=time.monotonic();(lab.root/"go-close").touch(exist_ok=False)
            request=eventually(lambda:optional("close-request.json"),"public shutdown requested",limit=2)
            assert request["stats"]["pending"]==1 and request["receipts"]==[]
            # Observe the local close callback before release; no waiting on the router under the DB lock.
            callback=eventually(lambda:optional("on-close-entered.json"),"public close hook",limit=2)
            assert competing_writer(lab.db,True)=="SQLITE_BUSY" and counts()==[0,0]
            lab.save(lab.root/"independent-cut.json",{"pending":pending,"request":request,"callback":callback,"counts":[0,0],"original_target_entries":0,"writer":"SQLITE_BUSY","source_pid":source_pid})
        finally:lock.execute("ROLLBACK")
    eventually(lambda:not has_running_pid(source_pid) and route_count(lab,"source.ready")==0,"source exit after shutdown",limit=5)
    elapsed=time.monotonic()-started;lab.names.discard("source")
    ended=optional("wait-ended.json");close=optional("normal-close-ended.json")
    lab.save(lab.root/"close-observation.json",{"wait_ended":ended,"normal_close_ended":close,"source_exited":True,"elapsed_s":elapsed,"declared_deadline_s":5})
    tail=require(lab.echo("unbound-control-after"),"completed")
    eventually(lambda:counts()==[0,0],"ordinary transport drain",limit=5)
    entries=executions(lab.root)
    originals=[r for r in entries if r["id"]=="node-unbound-close"]
    assert len(originals)<=1 and [r["message_id"] for r in entries if r["id"].startswith("unbound-control-")]==[before["message_id"],tail["message_id"]]
    audits=query(lab.db,"SELECT message_id,target,status,data FROM audit")
    for r in originals:assert any(a[0]==r["message_id"] and a[2]=="completed" for a in audits)
    final=snapshot(lab.db);assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    lab.save(lab.root/"peer-authority.json",{"controls":[ready,before,tail],"original_entries":originals,"audits":audits,"final":final})
    assert elapsed<=5 and ended is not None and close=={"ended":True},"unbound waiter did not report an outcome before source exit after SDK shutdown request"
    assert ended["result"]["status"]=="transport_closed" and ended["result"]["data"]["submitted"] is True and ended["receipts"]==[]
    return {"wait":"transport_closed","initial_id_observed":False,"original_target_executions":len(originals),"source_exit_s":elapsed}
