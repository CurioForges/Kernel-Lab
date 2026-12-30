"""Check ordinary Node-to-Python file reference interoperability."""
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
  "id": "object_node_to_python", "title": "A Node VFS handle resolves to original owner and bytes in Python",
  "families": ["G08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
  "sources": ["controller/lab.py", "domains/nodejs/object_to_python_probe.cjs",
              "domains/python/object_from_node_probe.py", "oracles/ledger.py",
              "scenarios/cases/object_python_to_node.py", "scenarios/cases/sdk_pair_routing.py",
              "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}

def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    node = shutil.which("node")
    assert node
    for path, digest in {entry: FROZEN_NODE_SHA, **{entry.with_name(n): h for n,h in HOOKS.items()}}.items():
        assert hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest
    repo = Path(__file__).resolve().parents[2]
    for role, command, args in (
        ("nodefiles", node, [str(repo / "domains/nodejs/object_to_python_probe.cjs"), str(entry)]),
        ("pyfiles", sys.executable, [str(repo / "domains/python/object_from_node_probe.py")])):
        spec=lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": command, "args": args,
                       "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)},
                       "auto_restart": False})
        rc, reply=lab.ctl("attach", "--spec", str(spec))
        assert rc==0, reply
        lab.names.add(role)
        wait_for(lambda:lab.ctl("handlers","--target",role+".prepare","--json")[1]
                 .get("data",{}).get("count")==1,role+" Ready")
    contents = {"nodefiles":bytes(range(256))*4096, "pyfiles":b"python-local-control"}
    meta = {}
    for role, data in contents.items():
        expected = {"owner":role, "path":"shared.bin", "size":len(data)}
        assert require(lab.call(role+".prepare","Prepare",{}), "completed")["data"] == expected
        meta[role]={**expected,"sha256":hashlib.sha256(data).hexdigest()}
    outer = require(lab.call("nodefiles.transfer","Transfer",{}), "completed")
    reply = outer["data"]["result"]
    expected={"remote":meta["nodefiles"],"own":meta["pyfiles"]}
    assert reply["status"]=="completed" and reply["message_id"]==outer["data"]["sent_id"]
    assert reply["data"]==expected, reply
    assert json.loads((lab.root/"python-received.json").read_bytes())=={"message_id":reply["message_id"],"result":expected}
    audit = query(lab.db,"SELECT source_domain,target,status,data FROM audit WHERE message_id=?",(reply["message_id"],))
    assert len(audit)==1 and audit[0][:3]==("nodefiles","pyfiles.receive","completed") and json.loads(audit[0][3])==expected
    objects = query(lab.db,"SELECT owner,virtual_path,size,physical_path FROM objects")
    assert len(objects)==2 and {row[0] for row in objects}==set(contents)
    for role,name,size,physical in objects:
        p=Path(physical).resolve(strict=True)
        assert name=="shared.bin" and size==len(contents[role])
        assert p.is_relative_to(lab.root.resolve()) and p.read_bytes()==contents[role]
    return {"source_sdk":"node","target_sdk":"python","message_id":reply["message_id"],"result":expected}
