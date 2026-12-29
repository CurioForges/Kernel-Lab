"""Check SDK-owned endpoint release rather than process-exit-only cleanup."""
import json
from pathlib import Path
import sys
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.notify_telemetry_semantics import wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {"id": "python_sdk_close_endpoint_release", "title": "Python SDK endpoint release after ordinary run return",
        "families": ["L07"], "scope": "partial family sample", "platforms": ["windows", "linux"],
        "sources": ["controller/lab.py", "domains/python/sdk_close_endpoint_probe.py", "oracles/ledger.py",
                    "scenarios/cases/notify_telemetry_semantics.py", "scenarios/cases/candidate_startup_rejections.py",
                    "scenarios/common.py"]}

def run(lab):
    root = lab.root
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_close_endpoint_probe.py"
    pids = {}
    for role in ("peer", "subject"):
        spec = root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(root),
                        "args": [str(fixture), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and reply["ok"], reply
        lab.names.add(role)
        pids[role] = reply["data"]["pid"]
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".echo", "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")
    assert len(set(pids.values())) == 2
    def read(name):
        p = root / ("close-endpoint-" + name + ".json")
        return wait_for(lambda: json.loads(p.read_bytes()) if p.is_file() else None, name)
    before = read("before")
    assert before["reply"]["status"] == "completed" and before["reply"]["data"] == {"token": "before"}
    assert before["sample"]["pid"] == pids["subject"] and has_running_pid(pids["subject"])
    assert before["sample"]["reader_alive"] and all(x["open"] for x in before["sample"]["endpoints"].values())
    (root / "close-endpoint-release").touch(exist_ok=False)
    at_close, returned = read("onclose"), read("returned")
    assert at_close["pid"] == returned["pid"] == pids["subject"]
    wait_for(lambda:not has_running_pid(pids["subject"]), "subject process exited")
    lab.names.discard("subject")
    wait_for(lambda: lab.ctl("handlers", "--target", "subject.echo", "--json")[1]
             .get("data",{}).get("count")==0, "old route removed")
    tail = require(lab.call("peer.echo","CloseEndpointEcho",{"token":"after"}),"completed")
    assert has_running_pid(pids["peer"])
    effects = jsonl(root/"close-endpoint-effects.jsonl")
    assert effects == [{"id":r["message_id"],"data":r["data"],"pid":pids["peer"]} for r in (before["reply"],tail)]
    audit = query(lab.db,"SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert len(audit)==2 and {r[0] for r in audit}=={e["id"] for e in effects} and all(r[2]=="completed" for r in audit)
    snap = snapshot(lab.db)
    assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0
    lab.save(root/"close-endpoint-witness.json",{"pids":pids,"before":before,"onclose":at_close,"returned":returned,
                                              "tail":tail,"effects":effects,"audit":audit,"snapshot":snap})
    assert not any(v["open"] for v in returned["endpoints"].values()), (
        "documented shutdown endpoint destruction not observed before application process exit", returned)
    return {"closed_endpoints":2,"reader_alive_after_return":returned["reader_alive"],"peer_completed":2}
