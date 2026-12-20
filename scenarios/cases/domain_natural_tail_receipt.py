"""Observe a target's ordinary SDK shutdown after its final business receipt."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "domain_natural_tail_receipt", "title": "Natural target exit preserves the final complete receipt",
    "families": ["J09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/tail_receipt_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0")
    role = "tailnatural"
    target = role + ".finish"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/tail_receipt_probe.py"
    spec = lab.root / "natural.json"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), role, "natural"], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add(role)
    pid = reply["data"]["pid"]

    def count():
        rc, view = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0, view
        return view["data"]["count"]

    wait_for(lambda: count() == 1, "natural target registered")
    assert has_running_pid(pid)
    receipt = require(lab.call(target, "Finish", {"mode": "tail"}), "completed")
    mid = receipt["message_id"]
    assert receipt["data"] == {"proof": "tail-tailnatural", "payload": "z" * 4096}
    wait_for(lambda: not has_running_pid(pid), "natural target exited")
    wait_for(lambda: count() == 0, "natural target route withdrawn")
    lab.names.discard(role)
    rejected = require(lab.call(target, "Finish", {"mode": "after_exit"}), "target_invalid")
    survivor = require(lab.echo("independent-after-natural-exit"), "completed")
    assert jsonl(lab.root / "tailnatural-entries.jsonl") == [{"mode": "tail", "id": mid, "pid": pid}]
    rows = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (mid,))
    assert [(target, "completed", receipt["data"])] == [(t, s, json.loads(d)) for t, s, d in rows]
    assert not query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))
    lab.save(lab.root / "natural-checkpoint.json", {
        "pid": pid, "pid_exited": True, "route_count_after": 0, "target": target,
        "tail_id": mid, "rejected_id": rejected["message_id"], "survivor_id": survivor["message_id"],
    })
    return {"natural_exit": True, "tail_message_id": mid, "tail_bytes": 4096,
            "other_domain_completed": True}
