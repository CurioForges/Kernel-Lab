"""A small real staged file hits a process-local OS write limit, not disk fill."""
import errno
import hashlib
import sys
from pathlib import Path
from oracles.ledger import query,snapshot
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE={"id":"local_staging_midwrite_failure","title":"Local mid-write file failure must not publish partial C4 object",
      "families":["G05"],"scope":"partial family sample","platforms":["linux"],
      "sources":["controller/lab.py","domains/python/local_staging_write_failure_probe.py","oracles/ledger.py",
                 "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}
def run(lab):
    assert sys.platform.startswith("linux")
    owner="stagefault";route=owner+".exercise"
    script=Path(__file__).resolve().parents[2]/"domains/python/local_staging_write_failure_probe.py"
    spec=lab.root/"stagefault.json"
    lab.save(spec,{"domain_id":owner,"command":sys.executable,"working_dir":str(lab.root),"args":[str(script),owner],
                   "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,out=lab.ctl("attach","--spec",str(spec));assert rc==0,out
    lab.names.add(owner)
    wait_for(lambda:lab.ctl("handlers","--target",route,"--json")[1].get("data",{}).get("count")==1,"fixture ready")
    def call(op,**kw):return require(lab.call(route,"Exercise",{"op":op,**kw}),"completed")
    def index():return query(lab.db,"select owner,virtual_path,object_id,physical_path,size from objects order by virtual_path")
    def digest(data):return hashlib.sha256(data).hexdigest()
    control=call("control");baseline=index()
    row,=baseline;control_file=Path(row[3])
    assert row[:2]==(owner,"control.bin") and control_file.read_bytes()==b"known committed neighbor"
    opened=call("open");assert opened["data"]=={"flushed":1024}
    staging=lab.root.resolve()/"objects"/".staging"/owner
    part,=list(staging.iterdir());assert part.is_file() and not part.is_symlink() and part.read_bytes()==b"A"*1024
    failed=call("fail-write")
    d=failed["data"]
    assert d["limit"]==4096 and d["restored"] and d["attempt"]["ok"] is False and d["attempt"]["errno"]==errno.EFBIG
    partial=part.read_bytes()
    assert partial==b"A"*1024+b"B"*3072 and d["stage_size"]==len(partial)
    assert index()==baseline and control_file.read_bytes()==b"known committed neighbor"
    lab.save(lab.root/"midwrite-before-close.json",{"baseline":baseline,"control":control,"opened":opened,
             "failure":failed,"stage":part.name,"stage_size":len(partial),"stage_sha256":digest(partial)})
    closed=call("close")
    assert closed["data"]["closed"] and closed["data"]["restored"]
    exposed=call("read",path="pending.bin")
    neighbor=call("read",path="control.bin")
    assert neighbor["data"]=={"status":"completed","owner":owner,"size":24,"sha256":digest(b"known committed neighbor")}
    after=index()
    parts=[{"name":f.name,"size":f.stat().st_size,"sha256":digest(f.read_bytes())} for f in staging.iterdir() if f.is_file()]
    published=[]
    for obj in after:
        f=Path(obj[3]);assert f.is_file() and f.resolve().parent==lab.root.resolve()/"objects"/owner
        published.append({"path":obj[1],"size":f.stat().st_size,"sha256":digest(f.read_bytes())})
    recovered=call("recovered");tail=call("read",path="recovered.bin")
    assert recovered["data"]=={"ok":True} and tail["data"]=={"status":"completed","owner":owner,"size":20,"sha256":digest(b"new ordinary control")}
    final=index()
    assert final[0]==row and control_file.read_bytes()==b"known committed neighbor"
    audit=query(lab.db,"select message_id,target,status,data from audit order by id")
    snap=snapshot(lab.db);assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0
    lab.save(lab.root/"midwrite-after-close.json",{"closed":closed,"exposed":exposed,"neighbor":neighbor,"after":after,
             "staged_remaining":parts,"published":published,"recovered":recovered,"tail":tail,"final":final,"audit":audit})
    assert after==baseline and exposed["data"]=={"status":"execution_failed","error":"object_not_found"},(
        "failed staged write unexpectedly became visible",exposed["data"])
    return {"errno":errno.EFBIG,"staged_bytes":len(partial),"published":False,"recovered_control":True}
