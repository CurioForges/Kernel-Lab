"""Normal Node SDK VFS handle explicitly read by the existing pinned Rust receiver."""
import hashlib
import os
from pathlib import Path
import shutil

from oracles.ledger import query
from scenarios.cases.object_python_to_node import HOOKS
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id":"object_node_to_rust","title":"Node-to-Rust ordinary file reference",
    "families":["G08"],"scope":"partial family sample","platforms":["windows","linux"],
    "sources":["controller/lab.py","domains/nodejs/object_to_rust_probe.cjs",
               "domains/object_rust_reference_probe.rs","oracles/ledger.py",
               "scenarios/cases/object_python_to_node.py","scenarios/cases/sdk_pair_routing.py",
               "scenarios/cases/rolling_generation_contracts.py","scenarios/common.py"],
}

def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    node = shutil.which("node")
    assert node
    for path,digest in {entry:FROZEN_NODE_SHA,**{entry.with_name(n):h for n,h in HOOKS.items()}}.items():
        assert hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==digest
    binary = Path(os.environ["LAB_RUST_REFERENCE_PROBE"]).resolve(strict=True)
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    assert digest == os.environ["LAB_RUST_REFERENCE_SHA256"]
    repo=Path(__file__).resolve().parents[2]
    for role,command,args in (("c4sender",node,[str(repo/"domains/nodejs/object_to_rust_probe.cjs"),str(entry)]),
                              ("c4receiver",str(binary),[])):
        spec=lab.root/(role+".json")
        lab.save(spec,{"domain_id":role,"command":command,"args":args,"working_dir":str(lab.root),
                       "env":{},"auto_restart":False})
        rc,reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0 and reply["ok"],reply
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+".prepare","--json")[1]
                 .get("data",{}).get("count")==1,role+" Ready")
    payloads={"c4sender":bytes(range(256))*4096,"c4receiver":b"rust-local-control"}
    for role,data in payloads.items():
        reply=require(lab.call(role+".prepare","Prepare",{}),"completed")
        assert reply["data"]=={"owner":role,"path":"shared.bin","size":len(data)}
    outer=require(lab.call("c4sender.transfer","Transfer",{}),"completed")
    delivered=outer["data"]["result"]
    assert delivered["message_id"]==outer["data"]["sent_id"] and delivered["status"]=="completed"
    expected={"remote_size":1048576,"own_size":18,
              "reference":{"__atelier_file__":{"owner":"c4sender","virtual_path":"shared.bin"}},"exact_match":True}
    assert delivered["data"]==expected
    actual={}
    for owner,name,size,physical in query(lab.db,"SELECT owner,virtual_path,size,physical_path FROM objects WHERE virtual_path=?",("shared.bin",)):
        assert owner in payloads and name=="shared.bin" and size==len(payloads[owner])
        path=Path(physical).resolve(strict=True)
        assert path.is_relative_to(lab.root.resolve()) and path.read_bytes()==payloads[owner]
        actual[owner]=hashlib.sha256(payloads[owner]).hexdigest()
    assert set(actual)==set(payloads)
    lab.save(lab.root/"rust-reference-receipt.json",outer)
    return {"rust_probe_sha256":digest,"child_id":delivered["message_id"],"outer_id":outer["message_id"],
            "result":delivered["data"],"source_hashes":actual}
