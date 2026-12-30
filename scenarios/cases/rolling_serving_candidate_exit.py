"""Real committed generation failure is not a pre-cutover rollback."""
import json
import sys
from pathlib import Path
from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {"id": "rolling_serving_candidate_exit", "title": "Committed rolling generation exits after serving a real call", "families": ["J04"], "scope": "partial family sample", "platforms": ["windows", "linux"], "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/serving_candidate_exit_probe.py", "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py", "scenarios/cases/candidate_startup_rejections.py"]}

def run(lab):
    lab.attach("worker0", "old")
    lab.attach("worker1", "peer")
    def routes(target):
        rc, r = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0, r
        return r["data"]["handlers"]
    old, = routes("worker0.echo")
    peer, = routes("worker1.echo")
    before = require(lab.echo("before-cutover"), "completed")
    assert before["data"]["generation"] == "old"
    spec = lab.root / "serving-candidate.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/serving_candidate_exit_probe.py"
    lab.save(spec, {"domain_id": "worker0", "command": sys.executable, "working_dir": str(lab.root), "args": [str(fixture)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, update = lab.ctl("update", "worker0", "--spec", str(spec))
    assert rc == 0, update
    current, = wait_for(lambda: routes("worker0.candidate_only"), "committed candidate route")
    assert current["status"] == "active" and current["instance_id"] != old["instance_id"]
    assert not routes("worker0.echo")
    active = require(lab.call("worker0.candidate_only", "Candidate", {}), "completed")
    effect = json.loads((lab.root/"serving-candidate-effect.json").read_bytes())
    assert active["data"] == effect and active["message_id"] == effect["message_id"]
    assert has_running_pid(effect["pid"]) and not (lab.root/"serving-candidate-exit.json").exists()
    lab.save(lab.root/"committed-witness.json", {"old":old,"current":current,"peer":peer,"update":update,"before":before,"active":active,"effect":effect})
    (lab.root/"exit-serving-candidate").touch(exist_ok=False)
    wait_for(lambda:not has_running_pid(effect["pid"]), "serving candidate exit")
    wait_for(lambda:not routes("worker0.candidate_only"), "failed generation retired")
    assert not routes("worker0.echo") and routes("worker1.echo") == [peer]
    gone = require(lab.call("worker0.candidate_only", "Candidate", {}), "target_invalid")
    old_gone = require(lab.echo("must-not-return-old"), "target_invalid")
    after = require(lab.echo("peer-after-exit", target="worker1.echo"), "completed")
    assert after["data"]["generation"] == "peer"
    assert json.loads((lab.root/"serving-candidate-exit.json").read_bytes()) == {"pid":effect["pid"],"code":37}
    assert [(e["id"],e["generation"],e["message_id"]) for e in executions(lab.root)] == [("before-cutover","old",before["message_id"]),("peer-after-exit","peer",after["message_id"])]
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0
    lab.names.discard("worker0") # already exited and removed from route catalog
    lab.save(lab.root/"final-witness.json", {"gone":gone,"old_gone":old_gone,"after":after,"final":final})
    return {"candidate_exit":37,"committed_call":active["message_id"],"peer_call":after["message_id"],"old_route_not_restored":True}
