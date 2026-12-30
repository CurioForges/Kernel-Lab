"""Send a Rust-owned ordinary file reference through the public SDK to all three SDKs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

from oracles.ledger import query
from scenarios.cases.object_python_to_node import HOOKS
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id":"object_rust_to_all","title":"Rust-origin ordinary file reference across three SDKs",
    "families":["G08"],"scope":"partial family sample","platforms":["windows","linux"],
    "sources":["controller/lab.py","domains/object_from_rust_probe.rs","domains/object_rust_reference_probe.rs",
               "domains/python/object_from_node_probe.py","domains/nodejs/object_node_pair_probe.cjs","oracles/ledger.py",
               "scenarios/cases/object_python_to_node.py","scenarios/cases/sdk_pair_routing.py",
               "scenarios/cases/rolling_generation_contracts.py","scenarios/common.py"],
}

def run(lab):
    entry=Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    node=shutil.which("node")
    assert node
    for path,digest in {entry:FROZEN_NODE_SHA,**{entry.with_name(n):h for n,h in HOOKS.items()}}.items():
        assert hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==digest
    binaries={}
    for label in ("SOURCE","REFERENCE"):
        path=Path(os.environ["LAB_RUST_"+label+"_PROBE"]).resolve(strict=True)
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest==os.environ["LAB_RUST_"+label+"_SHA256"]
        binaries[label]=(path,digest)
    repo=Path(__file__).resolve().parents[2]
    for role,command,args in (
        ("c4sender",str(binaries["SOURCE"][0]),[]),
        ("pyfiles",sys.executable,[str(repo/"domains/python/object_from_node_probe.py")]),
        ("nodereceiver",node,[str(repo/"domains/nodejs/object_node_pair_probe.cjs"),str(entry),"nodereceiver",str(lab.root)]),
        ("c4receiver",str(binaries["REFERENCE"][0]),[]),
    ):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":command,"args":args,"working_dir":str(lab.root),
                       "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
        rc,reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0 and reply["ok"],reply
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+".prepare","--json")[1].get("data",{}).get("count")==1,role+" Ready")
    payloads={"c4sender":bytes(range(256))*4096,"pyfiles":b"python-local-control",
              "nodereceiver":b"node-local-control","c4receiver":b"rust-local-control"}
    meta={}
    for role,data in payloads.items():
        expected={"owner":role,"path":"shared.bin","size":len(data)}
        reply=require(lab.call(role+".prepare","Prepare",{}),"completed")
        assert reply["data"]==expected
        meta[role]={**expected,"sha256":hashlib.sha256(data).hexdigest()}
    outer=require(lab.call("c4sender.transfer","Transfer",{}),"completed")
    children=outer["data"]["results"]
    assert len(children)==3 and len({x["sent_id"] for x in children})==3
    for role,child in zip(("pyfiles","nodereceiver","c4receiver"),children):
        rep=child["result"]
        assert rep["status"]=="completed" and rep["target"]==role+".receive" and rep["message_id"]==child["sent_id"]
        if role=="c4receiver":
            exp={"remote_size":1048576,"own_size":18,"reference":{"__atelier_file__":{"owner":"c4sender","virtual_path":"shared.bin"}},"exact_match":True}
        else:
            exp={"remote":meta["c4sender"],"own":meta[role]}
            path=lab.root/("python-received.json" if role=="pyfiles" else "node-received.json")
            assert json.loads(path.read_bytes())=={"message_id":rep["message_id"],"result":exp}
        assert rep["data"]==exp
        row,=query(lab.db,"SELECT source_domain,target,status,data FROM audit WHERE message_id=?",(rep["message_id"],))
        assert row[:3]==("c4sender",role+".receive","completed") and json.loads(row[3])==exp
    objects=query(lab.db,"SELECT owner,virtual_path,size,physical_path FROM objects")
    assert len(objects)==4 and {r[0] for r in objects}==set(payloads)
    for owner,name,size,physical in objects:
        path=Path(physical).resolve(strict=True)
        assert name=="shared.bin" and size==len(payloads[owner]) and path.is_relative_to(lab.root.resolve())
        assert path.read_bytes()==payloads[owner]
    return {"rust_binaries":{k:v[1] for k,v in binaries.items()},"results":children,"meta":meta}
