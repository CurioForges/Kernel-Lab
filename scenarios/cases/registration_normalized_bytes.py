"""The documented registration budget uses compact JSON UTF-8 bytes, not characters."""
import hashlib,json,sys
from pathlib import Path
from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE={"id":"registration_normalized_bytes","title":"ASCII and multibyte registration use identical normalized byte limits",
      "families":["B03"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/registration_normalized_bytes_probe.py",
                 "domains/python/registration_limits_probe.py","oracles/ledger.py","scenarios/common.py",
                 "scenarios/cases/rolling_generation_contracts.py"]}

def run(lab):
    role="byteprobe"
    probe=Path(__file__).resolve().parents[2]/"domains/python/registration_normalized_bytes_probe.py"
    spec=lab.root/"byteprobe.json"
    lab.save(spec,{"domain_id":role,"working_dir":str(lab.root),"command":sys.executable,
                   "args":[str(probe),role],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    rc,reply=lab.ctl("attach","--spec",str(spec))
    assert rc==0 and reply["ok"],reply
    lab.names.add(role)
    def catalog():
        rc,rep=lab.ctl("handlers","--domain",role,"--view","directory","--json")
        assert rc==0 and rep["ok"],rep
        return rep["data"]
    previous=wait_for(lambda:(d if (d:=catalog())["routes"]==[role+".check"] else None),"driver registered")
    evidence=[]
    for kind in ("ascii","multi"):
        for variant,delta in (("at",0),("above",1)):
            label=f"{kind}_{variant}"
            n=1048576+delta
            out=require(lab.call(role+".check","Check",{"label":label,"bytes":n}),"completed")
            record=out["data"]
            raw=(lab.root/(label+".json")).read_bytes()
            batch=json.loads(raw)
            text=raw.decode("utf-8")
            assert record["label"]==label and record["normalized_bytes"]==len(raw)==n
            assert record["normalized_chars"]==len(text) and record["sha256"]==hashlib.sha256(raw).hexdigest()
            assert raw==json.dumps(batch,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
            assert len(text)==n if kind=="ascii" else len(text)<1048576
            receipt=record["receipt"]
            current=catalog()
            if variant=="at":
                assert receipt["status"]=="completed" and set(receipt["data"]["registered_routes"])=={role+".check",role+".boundary"}
                assert current["routes"]==sorted([role+".check",role+".boundary"])
            else:
                assert receipt["status"]=="contract_invalid" and receipt["data"]["error"]=="handler_contract_limit" and receipt["data"]["field"]=="handlers"
                assert current==previous
            audit,=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(out["message_id"],))
            assert audit[:2]==(out["target"],out["status"]) and json.loads(audit[2])==record
            evidence.append({"record":record,"routes_before":previous["routes"],"routes_after":current["routes"],"out":out})
            previous=current
    lab.save(lab.root/"normalized-byte-evidence.json",evidence)
    return {"normalized_utf8_bytes":[1048576,1048577],"cases":4,"accepted":2,"rejected":2}

