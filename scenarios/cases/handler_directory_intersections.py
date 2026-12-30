"""Intersect documented SDK directory filters against actual registered owners."""
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.log_mode_isolation import wait_for
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "handler_directory_intersections",
    "title": "Directory exact and message-type intersections; full business scope",
    "families": ["B09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/discovery_client.py",
                "domains/python/message_contract_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/message_contract_fixture.py",
                "scenarios/cases/log_mode_isolation.py"],
}


def run(lab):
    attach(lab, "provider", "incoming")
    attach(lab, "beta", "send")
    source = Path(__file__).resolve().parents[2] / "domains/python/discovery_client.py"
    spec = lab.root / "inventory.json"
    lab.save(spec, {"domain_id": "inventory", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(source), "inventory"], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add("inventory")

    def ready():
        code, result = lab.ctl("handlers", "--target", "inventory.inspect", "--json")
        return code == 0 and result["data"]["count"] == 1

    wait_for(ready, "inventory fixture registered")

    business = ["beta.send", "inventory.inspect", "provider.incoming", "provider.outgoing"]
    checks = [
        ({"view": "directory", "scope": "business"}, business),
        ({"view": "directory", "scope": "business", "message_type": "Null"}, ["provider.incoming"]),
        ({"view": "directory", "target": "provider.incoming", "domain": "provider", "handler": "incoming",
          "message_type": "Null"}, ["provider.incoming"]),
        ({"view": "directory", "target": "provider.incoming", "domain": "beta", "handler": "incoming",
          "message_type": "Null"}, []),
        ({"view": "directory", "target": "provider.incoming", "domain": "provider", "handler": "incoming",
          "message_type": "null"}, []),
        ({"view": "full", "scope": "business"}, business),
        ({"view": "full", "scope": "builtin", "target": "provider.incoming"}, []),
    ]
    ids = []
    for filters, expected in checks:
        reply = require(lab.call("inventory.inspect", "Inspect", filters), "completed")
        assert reply["data"]["status"] == "completed", reply
        catalog = reply["data"]["data"]
        assert catalog["count"] == len(expected) and catalog["routes"] == expected, catalog
        assert [row["target"] for row in catalog["handlers"]] == expected
        for row in catalog["handlers"]:
            if filters["view"] == "full":
                assert row["contract"]["name"] == row["handler"] and row["contract"]["messages"]
            else:
                assert "contract" not in row and row["kind"] == "business"
        ids.append(reply["message_id"])
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (ids[-1],)) == [
            ("inventory.inspect", "completed")]
    trace = lab.root / "entered.jsonl"
    assert jsonl(trace) == []
    positive = require(lab.call("provider.incoming", "Primitive", 7), "completed")
    assert positive["data"] == {"echo": 7}
    assert jsonl(trace) == [{"id": positive["message_id"], "type": "Primitive", "value": 7}]
    assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (positive["message_id"],)) == [
        ("provider.incoming", "completed")]
    assert len(set(ids + [positive["message_id"]])) == len(checks) + 1
    return {"catalogs": len(checks), "business_routes": len(business), "example_executions": 0}
