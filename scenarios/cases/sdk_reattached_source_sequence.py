"""A reattached source makes a new ordinary SDK request under the same domain name."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "sdk_reattached_source_sequence",
    "title": "Fresh same-name source accepts its first ordinary SDK sequence",
    "families": ["C06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_pair_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    source = "reattachedsource"
    receiver = "sharedtarget"
    target = f"{receiver}.work"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_pair_probe.py"
    def handlers(role, handler):
        rc, reply = lab.ctl("handlers", "--target", f"{role}.{handler}", "--view", "directory", "--json")
        assert rc == 0, reply
        return reply["data"]["handlers"]

    def attach(role, handler):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable,
                       "args": [str(fixture), role, str(lab.root)], "working_dir": str(lab.root),
                       "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, (role, reply)
        lab.names.add(role)
        row, = wait_for(lambda: handlers(role, handler), role + " ready")
        assert row["instance_id"]
        return row["instance_id"]

    target_instance = attach(receiver, "work")
    expected, observed = [], []
    for generation in ("old", "new"):
        if generation == "new":
            rc, reply = lab.ctl("detach", source)
            assert rc == 0, reply
            lab.names.remove(source)
            wait_for(lambda: not handlers(source, "drive"), "old source route removed")
            assert jsonl(lab.root / f"{receiver}-entries.jsonl") == expected
        instance = attach(source, "drive")
        data = {"marker": generation}
        outer = require(lab.call(f"{source}.drive", "Drive", {"target": target, "input": data}),
                        "completed")["data"]
        mid, result = outer["sent_id"], outer["result"]
        assert mid and result["message_id"] == mid
        assert result["status"] == "completed" and result["data"] == {"echo": data}
        rows = query(lab.db, "SELECT logical_id,seq,source_domain,target,policy,status,data "
                            "FROM audit WHERE message_type='Work' AND message_id=?", (mid,))
        (logical, seq, origin, route, policy, terminal, payload), = rows
        assert logical and type(seq) is int
        assert (origin, route, policy, terminal, json.loads(payload)) == (
            source, target, "durable", "completed", result["data"])
        pending = state(lab.db, mid)
        assert not pending["live"] and not pending["outbox"], pending
        expected.append({"receiver": receiver, "id": mid, "input": data})
        observed.append({"source": source, "generation": generation, "instance_id": instance,
                         "logical_id": logical, "message_id": mid, "seq": seq})
        row, = handlers(receiver, "work")
        assert row["instance_id"] == target_instance
    assert len({sample["instance_id"] for sample in observed}) == 2, observed
    assert len({sample["seq"] for sample in observed}) == 1, observed
    assert len({sample["message_id"] for sample in observed}) == 2, observed
    assert len({sample["logical_id"] for sample in observed}) == 2, observed
    assert query(lab.db, "SELECT count(*) FROM audit WHERE message_type='Work' AND target=?", (target,)) == [(2,)]
    for suffix in ("entries", "effects"):
        assert jsonl(lab.root / f"{receiver}-{suffix}.jsonl") == expected
    return {"samples": observed, "physical_entries": 2, "business_effects": 2, "matching_terminal_rows": 2}
