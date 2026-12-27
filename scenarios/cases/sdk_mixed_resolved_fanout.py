"""Actual mixed resolved policies through one declared SDK submission."""
import json
import sys
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {"id": "sdk_mixed_resolved_fanout", "title": "One native fan-out with target-resolved Ephemeral and Durable",
        "families": ["C02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/sdk_mixed_resolved_fanout_probe.py", "oracles/ledger.py",
                    "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"]}

def run(lab):
    probe = Path(__file__).resolve().parents[2] / "domains/python/sdk_mixed_resolved_fanout_probe.py"
    for role, handler in (("mixed_receiver", "work"), ("mixed_issuer", "drive")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(probe), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                 .get("data", {}).get("count") == 1, role + " Ready")
    outer = require(lab.call("mixed_issuer.drive", "Drive", {}), "completed")
    reply = outer["data"]
    ids = reply["ids"]
    assert len(ids) == len(set(ids)) == 2
    q, worker = reply["results"]
    assert [q["message_id"], worker["message_id"]] == ids
    assert (q["target"], worker["target"]) == ("kernel.runtime", "mixed_receiver.work")
    assert q["status"] == worker["status"] == "completed"
    assert q["data"]["count"] == 1 and q["data"]["domains"][0]["domain_id"] == "mixed_receiver", q
    assert worker["data"] == {"marker": "lab receiver", "domain": "mixed_receiver"}
    traces = jsonl(lab.root / "mixed-receipts.jsonl")
    common = set()
    for receipt, policy in ((q, "ephemeral"), (worker, "durable")):
        mid = receipt["message_id"]
        rows = [r for r in traces if r["message_id"] == mid]
        assert [r["status"] for r in rows] == ["sent","received","started","completed"], rows
        assert {r["target"] for r in rows} == {receipt["target"]}
        assert {r["policy"] for r in rows} == {policy}, rows
        assert len({(r["logical_id"], r["seq"]) for r in rows}) == 1
        common.add((rows[0]["logical_id"], rows[0]["seq"]))
        assert rows[-1]["data"] == receipt["data"]
    assert len(traces) == 8 and len(common) == 1 and next(iter(common))[0]
    assert jsonl(lab.root / "mixed-executed.jsonl") == [{"message_id": ids[1], "delivery": "durable", "result": worker["data"]}]
    assert query(lab.db,"SELECT status FROM audit WHERE message_id=?", (ids[0],)) == []
    audit = query(lab.db,"SELECT source_domain,target,status,data FROM audit WHERE message_id=?", (ids[1],))
    assert len(audit) == 1 and (*audit[0][:3], json.loads(audit[0][3])) == ("mixed_issuer","mixed_receiver.work","completed",worker["data"])
    assert len(query(lab.db,"SELECT message_id FROM audit WHERE message_id=?", (outer["message_id"],))) == 1
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0 and not snap["duplicate_terminal"]
    return {"child_ids": ids, "logical_id": next(iter(common))[0], "resolved_policies": ["ephemeral", "durable"],
            "ordinary_effects": 1, "durable_child_audits": 1, "ledger": snap}
