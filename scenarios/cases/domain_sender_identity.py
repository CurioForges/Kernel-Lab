"""Positive source attribution for two ordinary registered SDK callers."""
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "domain_sender_identity",
    "title": "Registered SDK source identity agrees with the handler and durable audit",
    "families": ["A04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_identity_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    caller_roles = ("sourcealpha", "sourcebeta")
    receiver = "identitysink"
    target = receiver + ".work"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_identity_probe.py"
    registrations = {}
    for role, handler in ((receiver, "work"), *((role, "drive") for role in caller_roles)):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable,
                       "args": [str(fixture), role, str(lab.root)], "working_dir": str(lab.root),
                       "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and reply["data"]["pid"] > 0, reply
        lab.names.add(role)
        address = f"{role}.{handler}"
        def directory():
            rc, out = lab.ctl("handlers", "--target", address, "--view", "directory", "--json")
            assert rc == 0 and out["ok"], out
            return out["data"]["handlers"]

        row, = wait_for(directory, role + " ready")
        assert (row["domain"], row["target"], row["status"]) == (role, address, "active"), row
        assert row["instance_id"], row
        registrations[role] = row["instance_id"]
    assert len(set(registrations.values())) == 3

    data = {"label": "same-ordinary-payload"}
    expected = []
    for role in caller_roles:
        out = require(lab.call(role + ".drive", "Drive", {"target": target, "input": data}),
                      "completed")["data"]
        mid, reply = out["sent_id"], out["result"]
        assert reply["message_id"] == mid and reply["status"] == "completed", reply
        assert reply["data"] == {"echo": data, "observed_source": role}, reply
        assert query(lab.db, "SELECT source_domain,target,status FROM audit WHERE message_id=?", (mid,)) == [
            (role, target, "completed")]
        expected.append({"receiver": receiver, "id": mid, "input": data, "observed_source": role})
    assert expected[0]["id"] != expected[1]["id"]
    for suffix in ("entries", "effects"):
        assert jsonl(lab.root / f"{receiver}-{suffix}.jsonl") == expected
    return {"registrations": registrations, "executions": expected, "matching_audit_rows": 2}
