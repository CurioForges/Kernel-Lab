"""Unknown route and incompatible declared input do not affect an admitted sibling."""
import json
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "sdk_fanout_admission_order", "title": "Per-target admission and sibling order in SDK fan-out",
    "families": ["B07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_fanout_admission_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_fanout_admission_probe.py"
    for role, handler in (("fan_good", "work"), ("fan_strict", "work"), ("fan_issuer", "drive")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "args": [str(fixture), role],
                        "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        target = role + "." + handler
        wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1]
                 .get("data", {}).get("count") == 1, target + " ready")
    missing = lab.ctl("handlers", "--target", "fan_absent.work", "--json")[1]
    assert missing.get("data", {}).get("count") == 0, missing

    entries, ids, logical_ids = [], set(), set()
    def check(refused, order, rejected):
        marker = f"{refused}-{order}" if rejected else "strict-control"
        payload = {"refused": refused, "order": order, "marker": marker, "control": not rejected}
        outer = require(lab.call("fan_issuer.drive", "Drive", payload), "completed")["data"]
        bad = "fan_" + refused + ".work"
        good = "fan_good.work"
        targets = ([bad, good] if order == "before" else [good, bad]) if rejected else [bad]
        assert outer["targets"] == targets
        receipts = jsonl(lab.root / "receipts.jsonl")
        assert len(outer["results"]) == len(targets)
        shared = set()
        for target, result in zip(targets, outer["results"], strict=True):
            mid = result["message_id"]
            assert mid not in ids
            ids.add(mid)
            trace = [row for row in receipts if row["message_id"] == mid]
            assert trace and {row["target"] for row in trace} == {target}, trace
            assert len({(row["logical_id"], row["seq"]) for row in trace}) == 1
            shared.add(trace[0]["logical_id"])
            is_refused = bool(rejected and target == bad)
            status = rejected if is_refused else "completed"
            stages = [status] if is_refused else ["sent", "received", "started", "completed"]
            assert [row["status"] for row in trace] == stages, trace
            assert result["status"] == status and result["data"] == trace[-1]["data"], result
            audit = query(lab.db, "SELECT source_domain,target,status,data FROM audit WHERE message_id=?", (mid,))
            if not is_refused:
                assert result["data"] == {"marker": marker}
                entries.append({"target": target, "message_id": mid, "marker": marker})
                assert len(audit) == 1 and (*audit[0][:3], json.loads(audit[0][3])) == (
                    "fan_issuer", target, status, result["data"]), audit
            elif audit:
                assert len(audit) == 1 and audit[0][:3] == ("fan_issuer", target, status), audit
        assert len(shared) == 1 and shared.isdisjoint(logical_ids) and None not in shared, shared
        logical_ids.update(shared)

    for refused, refused_status in (("absent", "target_invalid"), ("strict", "contract_invalid")):
        for order in ("before", "after"):
            check(refused, order, refused_status)
    check("strict", "before", None)
    assert jsonl(lab.root / "entries.jsonl") == entries
    return {"fanouts": 4, "registered_strict_control": True, "executions": len(entries)}
