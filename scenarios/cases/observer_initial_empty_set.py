"""First observer snapshot when subscribing to a newly started, otherwise empty kernel."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.common import require

CASE = {
    "id": "observer_initial_empty_set",
    "title": "First observer snapshot of a new kernel with no pre-existing business domains",
    "families": ["H10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py",
                "domains/python/observer_initial_probe.py", "oracles/ledger.py", "scenarios/common.py"],
}

def run(lab):
    rc, baseline = lab.ctl("snapshot")
    assert rc == 0 and baseline["data"]["domains"] == [], baseline
    fixture = Path(__file__).resolve().parents[2] / "domains/python/observer_initial_probe.py"
    spec = lab.root / "firstobserver.json"
    lab.save(spec, {"domain_id":"firstobserver", "command":sys.executable,
                    "working_dir":str(lab.root),"args":[str(fixture)],
                    "env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0] == 0
    lab.names.add("firstobserver")
    deadline=time.monotonic()+8
    while True:
        rc, listing=lab.ctl("handlers","--target","firstobserver.subscribe","--view","directory","--json")
        if rc==0 and listing["data"]["count"]==1:
            break
        assert time.monotonic()<deadline, listing
        time.sleep(.04)
    rc, before=lab.ctl("snapshot")
    assert rc==0 and [r["domain_id"] for r in before["data"]["domains"]]==["firstobserver"]
    stream=lab.root/"first-snapshots.jsonl"
    assert not stream.exists()
    response=require(lab.call("firstobserver.subscribe","Subscribe",{}),"completed")
    assert response["data"]=={"subscribed":True}
    deadline=time.monotonic()+8
    while not stream.exists() or b"\n" not in stream.read_bytes():
        assert time.monotonic()<deadline,"missing first subscription snapshot"
        time.sleep(.04)
    first=jsonl(stream)[0]
    runtime=json.loads((lab.root/"before-runtime.json").read_bytes())
    expected={r["domain_id"]:(r["instance_id"],r["status"].lower()) for r in runtime["domains"]}
    actual={r["domain_id"]:(r["generation"],r["status"].lower()) for r in first["domains"]}
    assert first["stream_id"] and len(actual)==len(first["domains"])==runtime["count"]
    assert actual==expected and "firstobserver" in actual
    assert actual["firstobserver"]==(listing["data"]["handlers"][0]["instance_id"],"active")
    assert not any(k.startswith("worker") for k in actual)
    rc, unchanged=lab.ctl("snapshot")
    assert rc==0 and unchanged["data"]["domains"]==before["data"]["domains"]
    lab.attach("worker0","fresh")
    reply=require(lab.echo("after-initial-subscribe"),"completed")
    assert reply["data"]=={"id":"after-initial-subscribe","role":"worker0","generation":"fresh"}
    assert [r["message_id"] for r in executions(lab.root)]==[reply["message_id"]]
    assert query(lab.db,"SELECT target,status FROM audit WHERE message_id=?",(reply["message_id"],))==[("worker0.echo","completed")]
    lab.save(lab.root/"initial-empty-proof.json",{"baseline":baseline,"before":before,"first":first,"subscription":response,"business":reply})
    return {"preexisting_managed_domains":0,"first_visible_domains":len(actual),"business_calls":1}
