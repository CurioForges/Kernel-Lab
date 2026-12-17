"""One public fan-out per policy, with mixed independent receiver outcomes."""
import json
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "sdk_fanout_policy", "title": "One SDK send, two independent targets per delivery policy",
    "families": ["L01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_fanout_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_fanout_probe.py"
    for role, handler in (("fan_ok", "work"), ("fan_fail", "work"), ("fan_source", "drive")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "args": [str(fixture), role],
                        "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")[1]
                 .get("data", {}).get("count"), role + " ready")
    ids, logical = set(), set()
    oracle = {"fan_ok": [], "fan_fail": []}
    evidence = []
    for kind in ("Durable", "Volatile", "Ephemeral"):
        payload = {"kind": kind, "marker": "one-to-two"}
        reply = require(lab.call("fan_source.drive", "Drive", payload), "completed")["data"]
        children = reply["ids"]
        assert len(children) == len(set(children)) == 2 and not ids.intersection(children), reply
        ids.update(children)
        assert [r["message_id"] for r in reply["results"]] == children, reply
        record = {"policy": kind, "children": []}
        common = set()
        receipt_rows = jsonl(lab.root / "fan-receipts.jsonl")
        for role, mid, outcome, terminal in zip(("fan_ok", "fan_fail"), children, reply["results"],
                                                ("completed", "execution_failed"), strict=True):
            target = role + ".work"
            rows = [r for r in receipt_rows if r["message_id"] == mid]
            assert [r["status"] for r in rows] == ["sent", "received", "started", terminal], rows
            assert {r["target"] for r in rows} == {target}, rows
            assert len({r["seq"] for r in rows}) == len({r["logical_id"] for r in rows}) == 1, rows
            assert rows[0]["logical_id"] and rows[0]["seq"] is not None, rows
            common.add((rows[0]["logical_id"], rows[0]["seq"]))
            expected = {"role": role, "echo": payload}
            assert rows[-1]["data"] == outcome["data"] == expected and outcome["status"] == terminal, outcome
            oracle[role].append({"role": role, "kind": kind, "id": mid, "input": payload})
            ledger = state(lab.db, mid)
            assert not ledger["live"] and not ledger["outbox"], ledger
            audit = query(lab.db, "SELECT source_domain,target,status,data FROM audit WHERE message_id=?", (mid,))
            if kind == "Durable":
                assert len(audit) == 1 and (*audit[0][:3], json.loads(audit[0][3])) == (
                    "fan_source", target, terminal, expected), audit
            else:
                assert not audit, audit
            record["children"].append({"id": mid, "target": target, "result": terminal,
                                       "stages": [r["status"] for r in rows], "audit": bool(audit)})
        assert len(common) == 1, common
        request = common.pop()
        assert request not in logical, request
        logical.add(request)
        record["logical_id"], record["seq"] = request
        evidence.append(record)
    rows = jsonl(lab.root / "fan-receipts.jsonl")
    assert len(rows) == 24 and {r["message_id"] for r in rows} == ids, rows
    for role in oracle:
        assert jsonl(lab.root / (role + "-entries.jsonl")) == oracle[role]
    assert jsonl(lab.root / "fan_ok-effects.jsonl") == oracle["fan_ok"]
    assert not jsonl(lab.root / "fan_fail-effects.jsonl")
    return {"fanouts": evidence, "physical_entries": 6, "business_effects": 3, "sdk": "python"}
