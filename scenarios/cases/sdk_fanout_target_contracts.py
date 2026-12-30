"""Target-bound result contracts for a single ordinary Durable SDK fan-out."""
import json
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "sdk_fanout_target_contracts", "title": "One SDK fan-out with target-bound contracts",
    "families": ["B07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_fanout_contract_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_fanout_contract_probe.py"
    expected = {"accept": ("text", "completed", {"text": "marker"}),
                "reject": ("declined", "execution_failed", {"declined": "marker"}),
                "alternate": ("count", "completed", {"count": 6})}
    catalog = {}
    for role, handler in [(role, "work") for role in expected] + [("issuer", "drive")]:
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "args": [str(fixture), role],
                        "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        target = f"{role}.{handler}"
        def discover():
            data = lab.ctl("handlers", "--target", target, "--json")[1].get("data", {})
            return data if data.get("count") == 1 else None
        catalog[role] = wait_for(discover, target + " ready")
    lab.save(lab.root / "fanout-catalog.json", catalog)
    for role, (field, _, _) in expected.items():
        handler, = catalog[role]["handlers"]
        message, = handler["contract"]["messages"]
        assert message["result_schema"]["required"] == [field], message
    outer = require(lab.call("issuer.drive", "Drive", {"marker": "marker"}), "completed")
    children = outer["data"]["children"]
    assert len(children) == len(expected) == len({r["message_id"] for r in children}), children
    receipts = jsonl(lab.root / "receipts.jsonl")
    effects = jsonl(lab.root / "dispatches.jsonl")
    assert len(receipts) == 12 and len(effects) == 3, (receipts, effects)
    assert len({(r["logical_id"], r["seq"]) for r in receipts}) == 1
    for role, child in zip(expected, children, strict=True):
        _, terminal, value = expected[role]
        mid = child["message_id"]
        target = role + ".work"
        assert child["status"] == terminal and child["data"] == value, child
        trace = [r for r in receipts if r["message_id"] == mid]
        assert [r["status"] for r in trace] == ["sent", "received", "started", terminal], trace
        assert {r["target"] for r in trace} == {target} and trace[-1]["data"] == value, trace
        assert [e for e in effects if e["message_id"] == mid] == [
            {"role": role, "message_id": mid, "marker": "marker"}], effects
        row, = query(lab.db, "SELECT source_domain,target,status,data FROM audit WHERE message_id=?", (mid,))
        assert (*row[:3], json.loads(row[3])) == ("issuer", target, terminal, value), row
    return {"outer": outer["message_id"], "children": children}
