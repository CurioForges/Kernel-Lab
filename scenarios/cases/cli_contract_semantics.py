"""Compare admitted CLI calls against ordinary Python SDK calls on one target set."""
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.message_contract_fixture import attach
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "cli_contract_semantics", "title": "CLI and SDK agree on ordinary contract outcomes",
    "families": ["K09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/message_contract_probe.py",
                "domains/python/contract_compare_sdk_probe.py", "oracles/ledger.py", "scenarios/common.py",
                "scenarios/message_contract_fixture.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
REQUESTS = (
    ("target", "provider.absent", "Object", {"value": "text"}, "target_invalid", None),
    ("type", "provider.incoming", "NotRegistered", {}, "contract_invalid", None),
    ("input", "provider.incoming", "Object", {"value": 7}, "contract_invalid", None),
    ("result", "provider.outgoing", "Run", {"mode": "wrong_result"}, "response_contract_invalid",
     {"mode": "wrong_result"}),
    ("control", "provider.incoming", "Object", {"value": "text"}, "completed",
     {"type": "Object", "value": {"value": "text"}}),
)


def run(lab):
    attach(lab, "provider", "incoming")
    script = Path(__file__).resolve().parents[2] / "domains/python/contract_compare_sdk_probe.py"
    spec = lab.root / "sdk-client.json"
    lab.save(spec, {"domain_id": "sdk_client", "command": sys.executable, "args": [str(script)],
                    "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("sdk_client")
    wait_for(lambda: lab.ctl("handlers", "--target", "sdk_client.compare", "--json")[1]
             .get("data", {}).get("count"), "SDK caller ready")
    entries = lab.root / "entered.jsonl"
    effects = lab.root / "effect.jsonl"
    expected_entries = []
    ids = set()
    results = {}
    for label, target, kind, data, status, entry in REQUESTS:
        for adapter in ("cli", "python_sdk"):
            if adapter == "cli":
                reply = require(lab.call(target, kind, data), status)
            else:
                reply = require(lab.call("sdk_client.compare", "Compare", {
                    "target": target, "kind": kind, "input": data,
                }), "completed")["data"]
                assert reply["status"] == status, reply
            mid = reply["message_id"]
            assert mid and mid not in ids, reply
            ids.add(mid)
            if entry:
                expected_entries.append({"id": mid, **entry})
            assert jsonl(entries) == expected_entries and not jsonl(effects), label
            details = reply["data"]
            if label in {"type", "input", "result"}:
                assert details["target"] == target
                assert details["message_type"] == kind
                assert details["field"] == {"type": "message_type", "input": "data", "result": "result"}[label]
            if label == "control":
                assert details == {"echo": data}
            audit = query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,))
            if entry:
                assert audit == [(status,)], audit
            results.setdefault(label, {})[adapter] = {"status": status, "details": details, "id": mid,
                                                       "handler_entered": entry is not None}
        a, b = (results[label][key]["details"] for key in ("cli", "python_sdk"))
        assert a == b, (label, a, b)
    return {"comparisons": results, "provider_entry_count": len(expected_entries), "effect_count": 0}
