"""G04.02: public C4 lookup rejects a null path; ordinary path remains usable."""
import hashlib
from pathlib import Path
import sys
from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE={"id":"object_python_path_input","title":"C4 lookup rejects null path and retains ordinary object","families":["G04"],"scope":"partial family sample","platforms":["linux","windows"],"sources":["controller/lab.py","domains/python/object_path_input_probe.py","oracles/ledger.py","scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}

def run(lab):
    owner="pathinput"
    script=Path(__file__).resolve().parents[2]/"domains/python/object_path_input_probe.py"
    spec=lab.root/"pathinput.json"
    lab.save(spec,{"domain_id":owner,"command":sys.executable,"working_dir":str(lab.root),"args":[str(script)],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,reply=lab.ctl("attach","--spec",str(spec))
    assert rc==0,reply
    lab.names.add(owner)
    wait_for(lambda:lab.ctl("handlers","--target",owner+".lookup","--json")[1].get("data",{}).get("count")==1,"lookup registered")
    creation=require(lab.call(owner+".create","Create",{}),"completed")
    name="reports/sample.bin"
    sql="SELECT object_id,owner,virtual_path,physical_path,size,file_type,file_mtime,ref_count,created_at,updated_at FROM objects ORDER BY owner,virtual_path"
    before=query(lab.db,sql)
    ident,found,path,file,size,*_=before[0]
    assert len(before)==1 and (found,path)==(owner,name)
    physical=Path(file).resolve()
    root=(lab.root/"objects"/owner).resolve()
    assert physical.parent==root and physical.name==ident and list(root.iterdir())==[physical]
    original=physical.read_bytes()
    assert original==b"ordinary C4 lookup control" and len(original)==size
    def lookup(value):
        return require(lab.call(owner+".lookup","Lookup",{"name":value}),"completed")
    first=lookup(name)
    invalid=lookup(None)
    second=lookup(name)
    after=query(lab.db,sql)
    proof={"creation":creation,"before":before,"first":first,"invalid":invalid,"second":second,"after":after}
    lab.save(lab.root/"path-input-proof.json",proof)
    assert invalid["data"]["status"]=="contract_invalid",invalid
    assert invalid["data"]["data"].get("error") in ("missing_virtual_path","invalid_handler_input"),invalid
    assert "owner" not in invalid["data"]["data"] and "physical_path" not in invalid["data"]["data"]
    expected={"owner":owner,"virtual_path":name,"size":size}
    for v in (first,second):
        assert v["data"]["status"]=="completed" and v["data"]["data"]==expected
        assert v["data"]["sha256"]==hashlib.sha256(original).hexdigest()
    assert len({v["data"]["message_id"] for v in (first,invalid,second)})==3
    assert before==after and physical.read_bytes()==original and list(root.iterdir())==[physical]
    for v in (creation,first,invalid,second):
        r,=query(lab.db,"SELECT status,data FROM audit WHERE message_id=?",(v["message_id"],))
        assert r[0]=="completed" and __import__("json").loads(r[1])==v["data"]
    return proof
