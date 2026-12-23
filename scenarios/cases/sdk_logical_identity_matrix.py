"""Compare full ordinary cross-SDK logical identities against receiver and audit."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from oracles.ledger import query, jsonl
from scenarios.common import require
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.cases.rolling_generation_contracts import wait_for

CASE={"id":"sdk_logical_identity_matrix","title":"All nine SDK pairs preserve logical identity",
      "families":["L01"],"scope":"partial family sample","platforms":["windows","linux"],
      "sources":["controller/lab.py","domains/python/sdk_logical_probe.py","domains/nodejs/sdk_logical_probe.cjs",
                 "domains/sdk_logical_probe.rs","oracles/ledger.py","scenarios/common.py",
                 "scenarios/cases/sdk_pair_routing.py","scenarios/cases/rolling_generation_contracts.py"]}

def run(lab):
    node=shutil.which("node")
    entry=Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert node and hashlib.sha256(entry.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==FROZEN_NODE_SHA
    rust=Path(os.environ["LAB_RUST_LOGICAL_PROBE"]).resolve(strict=True)
    digest=hashlib.sha256(rust.read_bytes()).hexdigest()
    assert digest==os.environ["LAB_RUST_LOGICAL_SHA256"]
    repo=Path(__file__).resolve().parents[2]
    languages=("python","node","rust")
    for lang in languages:
        for role in (lang+"_source",lang+"_target"):
            if lang=="python":
                command,args=sys.executable,[str(repo/"domains/python/sdk_logical_probe.py"),role,str(lab.root)]
            elif lang=="node":
                command,args=node,[str(repo/"domains/nodejs/sdk_logical_probe.cjs"),str(entry),role,str(lab.root)]
            else:
                command,args=str(rust),[role,str(lab.root)]
            spec=lab.root/(role+".json")
            lab.save(spec,{"domain_id":role,"command":command,"args":args,"working_dir":str(lab.root),
                           "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
            rc,out=lab.ctl("attach","--spec",str(spec))
            assert rc==0 and out["ok"]
            lab.names.add(role)
            wait_for(lambda:lab.ctl("handlers","--target",role+".work","--json")[1].get("data",{}).get("count")==1,role+" Ready")
    expected={lang+"_target":[] for lang in languages}
    ids=set(); logical=set(); evidence=[]
    for issuer in languages:
        for receiver in languages:
            role=receiver+"_target"
            target=role+".work"
            payload={"variant":issuer+"-"+receiver,"values":[None,False,0,"test"]}
            outer=require(lab.call(issuer+"_source.drive","Drive",{"target":target,"input":payload}),"completed")
            result=outer["data"]["result"]
            mid=outer["data"]["sent_id"]
            lid=result["logical_id"]
            assert isinstance(lid,str) and lid and lid not in logical and mid not in ids
            assert result["message_id"]==mid and result["target"]==target and result["status"]=="completed"
            assert result["data"]=={"echo":payload}
            ids.add(mid); logical.add(lid)
            row,=query(lab.db,"SELECT logical_id,seq,source_domain,target,status,data FROM audit WHERE message_id=?",(mid,))
            assert row[:5]==(lid,result["seq"],issuer+"_source",target,"completed") and json.loads(row[5])==result["data"]
            expected[role].append({"receiver":role,"id":mid,"logical_id":lid,"input":payload})
            evidence.append({"issuer":issuer,"receiver":receiver,"id":mid,"logical_id":lid,"seq":result["seq"]})
    assert len(ids)==len(logical)==9
    for role,records in expected.items():
        for suffix in ("entries","effects"):
            assert jsonl(lab.root/(role+"-"+suffix+".jsonl"))==records
    return {"pairs":evidence,"rust_probe_sha256":digest}
