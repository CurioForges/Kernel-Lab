"""Cold SDK readback distinguishes committed bytes from retained overwrite staging."""
from pathlib import Path
import sys
from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE={
    "id":"object_staging_reconnect_readback","title":"C4 cold reconnect reads committed object with retained staging",
    "families":["G09"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/object_rename_probe.py","oracles/ledger.py",
               "scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"],
}

def run(lab):
    owner="objectfault"; route=owner+".exercise"
    fixture=Path(__file__).resolve().parents[2]/"domains/python/object_rename_probe.py"
    spec=lab.root/"rename-probe.json"
    lab.save(spec,{"domain_id":owner,"command":sys.executable,"working_dir":str(lab.root),
                   "args":[str(fixture),owner],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    import psutil
    def attach():
        rc, reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0,reply
        lab.names.add(owner)
        def routes():
            return lab.ctl("handlers","--target",route,"--json")[1].get("data",{}).get("handlers")
        rows=wait_for(routes,"fixture ready")
        assert len(rows)==1
        return rows[0]["instance_id"],psutil.Process(reply["data"]["pid"])
    old_instance,old_process=attach()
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
    rc,reply=lab.ctl("detach",owner)
    assert rc==0,reply
    lab.names.remove(owner)
    wait_for(lambda:not old_process.is_running(),"old SDK process exited")
    assert lab.ctl("handlers","--target",route,"--json")[1]["data"]["count"]==0
    assert index()==baseline and staged.read_bytes()==b"replacement data" and path.read_bytes()==b"original bytes"
    new_instance,new_process=attach()
    assert new_instance>old_instance and new_process.is_running() and not old_process.is_running()
    cold=invoke("read")
    peer=invoke("read-neighbor")
    assert cold["data"]==original["data"]=={"owner":owner,"path":"shared.bin","content":"original bytes"}
    assert peer["data"]=={"owner":owner,"path":"neighbor.bin","content":"neighbor untouched"}
    assert staged.read_bytes()==b"replacement data" and index()==baseline
    assert path.read_bytes()==b"original bytes" and neighbor_path.read_bytes()==b"neighbor untouched"
    lab.save(lab.root/"staging-reconnect-witness.json",{"original":original,"cold":cold,"neighbor":peer,
             "final":index(),"old_instance":old_instance,"new_instance":new_instance,
             "old_pid":old_process.pid,"new_pid":new_process.pid,"old_exited":not old_process.is_running(),
             "staging_name":staged.name,"staging_bytes":staged.read_bytes().decode(),"retry_sent":False})
    return {"actual_overwrite_failure":True,"cold_reconnect":True,"staging_retained":True,
            "authoritative_readback":True,"retry_sent":False}
