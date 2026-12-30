"""A fresh domain has no routes before or after rejection of a 129-handler registration."""
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {"id": "fresh_registration_limit", "title": "Fresh domain registration count refusal publishes no handlers",
        "families": ["B03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/fresh_registration_limit_probe.py",
                    "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py",
                    "scenarios/cases/rolling_generation_contracts.py"]}

def run(lab):
    role = "freshlimits"
    lab.attach("worker0")
    def cat(domain):
        rc, rep = lab.ctl("handlers", "--domain", domain, "--view", "full", "--json")
        assert rc == 0 and rep["ok"], rep
        return rep["data"]
    before, control = cat(role), cat("worker0")
    assert before["count"] == 0 and before["routes"] == [] and control["count"] > 0
    first = require(lab.echo("before-fresh-registration"), "completed")
    path = lab.root / "freshlimits.json"
    probe = Path(__file__).resolve().parents[2] / "domains/python/fresh_registration_limit_probe.py"
    lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(probe), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, attach = lab.ctl("attach", "--spec", str(path))
    if rc == 0:
        lab.names.add(role)
    refusal_file = lab.root / "register-refusal.json"
    wait_for(lambda: refusal_file.exists() and refusal_file.stat().st_size > 0, "fresh domain SDK registration refusal")
    refusal = json.loads(refusal_file.read_text(encoding="utf-8"))
    batch = json.loads((lab.root / "declared-batch.json").read_text(encoding="utf-8"))
    assert len(batch) == 129 and len({x["name"] for x in batch}) == 129
    assert refusal["status"] == "contract_invalid" and refusal["data"]["error"] == "handler_contract_limit"
    assert refusal["data"]["field"] == "handlers" and refusal["message_id"]
    after = cat(role)
    assert after == before and cat("worker0") == control
    assert not (lab.root / "unexpected-ready").exists()
    assert not (lab.root / "unexpected-slot-entry.jsonl").exists()
    last = require(lab.echo("after-fresh-registration"), "completed")
    entries = jsonl(lab.root / "worker0-executions.jsonl")
    assert [x["message_id"] for x in entries] == [first["message_id"], last["message_id"]]
    for reply in (first, last):
        row, = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (reply["message_id"],))
        assert row[:2] == ("worker0.echo", "completed") and json.loads(row[2]) == reply["data"]
    assert cat(role) == before and cat("worker0") == control
    proof = {"before": before, "after": after, "peer": control, "refusal": refusal,
             "batch_count": len(batch), "attach": attach, "attach_exit": rc,
             "first": first, "last": last}
    lab.save(lab.root / "fresh-registration-proof.json", proof)
    return proof
