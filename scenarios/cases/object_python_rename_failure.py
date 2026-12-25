"""A genuine rename failure during ordinary overwrite preserves owner-local index and staging."""
from pathlib import Path
import sys
from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE={
    "id":"object_python_rename_failure","title":"C4 overwrite rename failure leaves staged bytes for explicit retry",
    "families":["G06"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/object_rename_probe.py","oracles/ledger.py",
               "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"],
}

def run(lab):
    owner="objectfault"; route=owner+".exercise"
    fixture=Path(__file__).resolve().parents[2]/"domains/python/object_rename_probe.py"
    spec=lab.root/"rename-probe.json"
    lab.save(spec,{"domain_id":owner,"command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(fixture),owner],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add(owner)
    wait_for(lambda:lab.ctl("handlers","--target",route,"--json")[1].get("data",{}).get("count")==1,"fixture ready")
    def invoke(op):
        return require(lab.call(route,"OwnerObject",{"op":op}),"completed")
    def index():
        return query(lab.db,"SELECT * FROM objects ORDER BY virtual_path")
    assert invoke("put")["data"]=={"written":14}
    assert invoke("neighbor")["data"]=={"written":18}
    baseline=index()
    neighbor,target=baseline
    assert neighbor[2]=="neighbor.bin" and target[2]=="shared.bin"
    root=lab.root.resolve()/"objects"/owner
    path=Path(target[3]); neighbor_path=Path(neighbor[3])
    for obj,p in ((target,path),(neighbor,neighbor_path)):
        assert obj[1]==owner and p==root/obj[0] and p.resolve(strict=True)==p and p.is_file() and not p.is_symlink()
    assert path.read_bytes()==b"original bytes" and neighbor_path.read_bytes()==b"neighbor untouched"
    held=lab.root.resolve()/"preserved-original.bin"
    assert not held.exists() and not held.is_symlink()
    staging=lab.root.resolve()/"objects"/".staging"/owner
    assert staging.is_dir() and not list(staging.iterdir()),staging
    path.rename(held)
    try:
        path.mkdir()
        marker=path/"fixture-marker.txt"
        marker.write_bytes(b"isolated nonempty destination directory")
        failure=invoke("overwrite")
        d=failure["data"]
        assert d["status"]=="execution_failed" and d["data"]["error"]=="object_put_failed",failure
        assert d["data"]["reason"].startswith("object_rename_failed: "),d
        assert d["message_id"] is None and index()==baseline
        assert path.is_dir() and marker.read_bytes()==b"isolated nonempty destination directory"
        assert held.read_bytes()==b"original bytes" and neighbor_path.read_bytes()==b"neighbor untouched"
        staged,=list(staging.iterdir())
        assert staged.is_file() and not staged.is_symlink() and staged.read_bytes()==b"replacement data"
        lab.save(lab.root/"rename-failure-witness.json",{"before":baseline,"after":index(),"failure":failure,
                 "destination_type":"nonempty_directory","marker":marker.read_bytes().decode(),"staged":staged.name,
                 "staged_bytes":staged.read_bytes().decode(),"preserved":held.read_bytes().decode(),
                 "neighbor":neighbor_path.read_bytes().decode()})
    finally:
        if path.is_dir() and not path.is_symlink():
            marker.unlink()
            path.rmdir()
        assert not path.exists() and not path.is_symlink()
        held.rename(path)
    assert index()==baseline and path.read_bytes()==b"original bytes"
    original=invoke("read")
    assert original["data"]=={"owner":owner,"path":"shared.bin","content":"original bytes"}
    # A deliberate explicit retry uses the already flushed SDK staging file.
    retry=invoke("retry")
    assert retry["data"]=={"physical_path":str(path),"owner":owner,"virtual_path":"shared.bin","size":16},retry
    assert not staged.exists() and path.read_bytes()==b"replacement data"
    changed=invoke("read");peer=invoke("read-neighbor")
    assert changed["data"]=={"owner":owner,"path":"shared.bin","content":"replacement data"}
    assert peer["data"]=={"owner":owner,"path":"neighbor.bin","content":"neighbor untouched"}
    final=index()
    assert final[0]==neighbor and final[1][:4]==target[:4] and final[1][4]==16
    lab.save(lab.root/"rename-recovery-witness.json",{"original":original,"retry":retry,"changed":changed,"neighbor":peer,"final":final})
    return {"operation":"rename","actual_overwrite_failure":True,"preserved_index":True,"same_identity_retry":True}
