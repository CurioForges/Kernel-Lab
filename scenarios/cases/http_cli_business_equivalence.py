"""Compare ordinary public HTTP and CLI calls to the same isolated runtime."""
import http.client
import json
import re
import subprocess
import sys
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE={"id":"http_cli_business_equivalence","title":"Loopback-only public HTTP and CLI share ordinary business invocation",
      "families":["K09"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/probe.py","oracles/ledger.py",
                 "scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py"]}

def run(lab):
    # Start the test-owned runtime with the documented optional HTTP entrance.
    # Preserve the original runner and use an OS-assigned loopback-only port.
    lab.close()
    assert lab.p.poll() is not None
    flags={"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {"start_new_session":True}
    log=lab.root/"http-kernel.log"
    with log.open("wb") as out:
        lab.p=subprocess.Popen([str(lab.args.kernel),"--control-pipe",lab.pipe,"--control-token",lab.token,
                  "--db",str(lab.db),"--root",str(lab.root/"objects"),"--http-listen","127.0.0.1:0"],
                  cwd=lab.root,env=lab.env,stdout=out,stderr=out,**flags)
    assert wait_for(lambda:lab.ctl("ping")[0]==0,"HTTP-enabled isolated kernel",10)
    def endpoint():
        assert lab.p.poll() is None
        m=re.search(r"HTTP invocation listening on (?:[A-Za-z]+\()?127\.0\.0\.1:(\d+)",log.read_text("utf-8",errors="replace"))
        return int(m[1]) if m else None
    port=wait_for(endpoint,"actual loopback listener",10)
    assert 0<port<65536
    lab.names.clear()
    lab.attach("worker0")
    data={"id":"ordinary-http-cli-parity","mode":"echo"}
    first=require(lab.call("worker0.echo","Echo",data),"completed")
    envelope={"message_type":"Echo","params":{},"data":data}
    body=json.dumps(envelope,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=6)
    try:
        conn.request("POST","/atelier/worker0/echo",body=body,headers={
            "Content-Type":"application/vnd.atelier.invoke+json"})
        reply=conn.getresponse()
        raw=reply.read()
        assert reply.status==200 and reply.getheader("Content-Type")=="application/json",(reply.status,raw)
        second=json.loads(raw)
    finally:
        conn.close()
    third=require(lab.call("worker0.echo","Echo",data),"completed")
    expected={"id":data["id"],"role":"worker0","generation":"old"}
    receipts=[first,second,third]
    assert len({r["message_id"] for r in receipts})==3
    assert all(r["data"]==expected and r["target"]=="worker0.echo" and r["status"]=="completed"
               and r["policy"]=="durable" and r["message_type"]=="Echo" for r in receipts),receipts
    entries=jsonl(lab.root/"worker0-executions.jsonl")
    assert entries==[{"id":data["id"],"role":"worker0","generation":"old","message_id":r["message_id"],"mode":"echo"} for r in receipts]
    audit=query(lab.db,"select message_id,source_domain,target,status,data from audit order by id")
    assert len(audit)==3 and len({r[1] for r in audit})==1
    assert [(r[0],r[2],r[3],json.loads(r[4])) for r in audit]==[(r["message_id"],r["target"],r["status"],r["data"]) for r in receipts]
    assert query(lab.db,"pragma integrity_check")==[("ok",)]
    lab.save(lab.root/"public-http-witness.json",{"endpoint":["127.0.0.1",port],"kernel_pid":lab.p.pid,
             "method":"POST","path":"/atelier/worker0/echo","content_type":"application/vnd.atelier.invoke+json",
             "body":body.decode("utf-8"),"http_status":reply.status,"response_content_type":reply.getheader("Content-Type"),
             "response_body":raw.decode("utf-8"),"cli_before":first,"http":second,"cli_after":third,"audit":audit})
    return {"ordinary_http_completed":True,"same_authoritative_payload":True,"distinct_ids":3,"loopback_only":True}
