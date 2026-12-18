"""Compare public discovery views without calling the advertised examples."""
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "handler_discovery_views", "title": "Catalog projections, exact filters and typed errors",
    "families": ["B09", "B10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/discovery_client.py",
                "domains/python/message_contract_probe.py", "scenarios/message_contract_fixture.py",
                "scenarios/common.py", "oracles/ledger.py"],
}


def run(lab):
    attach(lab, "provider", "incoming")
    fixture = Path(__file__).resolve().parents[2] / "domains/python/discovery_client.py"
    path = lab.root / "discovery-client.json"
    lab.save(path, {"domain_id": "observer", "command": sys.executable, "working_dir": str(lab.root),
                   "args": [str(fixture), "observer"], "env": {"PYTHONPATH": str(lab.sdk)},
                   "auto_restart": False})
    rc, r = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"discovery client attach failed: {r}")
    lab.names.add("observer")
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        rc, r = lab.ctl("handlers", "--target", "observer.inspect", "--json")
        if not rc and r["data"]["count"] == 1:
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("SDK discovery fixture did not register")

    def cli(*args):
        rc, r = lab.ctl("handlers", "--json", *args)
        assert rc == 0, r
        return r["data"]

    def sdk(**query):
        return require(lab.call("observer.inspect", "Inspect", query), "completed")["data"]

    def completed(**query):
        result = sdk(**query)
        assert result["status"] == "completed", result
        return result["data"]

    target = "provider.incoming"
    directory = cli("--view", "directory", "--scope", "business", "--domain", "provider")
    assert directory["routes"] == [target, "provider.outgoing"], directory
    assert all("contract" not in r and r["kind"] == "business" for r in directory["handlers"]), directory
    assert completed(view="directory", scope="business", domain="provider") == directory
    # Independently derive the permitted public shapes and fields from the fixture.
    selected = completed(view="directory", target=target)
    assert selected == {"count": 1, "description": "Kernel Lab synthetic contract checks", "routes": [target],
                        "handlers": [directory["handlers"][0]]}, selected
    row, = selected["handlers"]
    common = {"description", "domain", "handler", "target", "instance_id", "status"}
    assert set(row) == common | {"kind", "version", "message_types"}, row
    assert (row["domain"], row["handler"], row["kind"], row["target"], row["version"]) == (
        "provider", "incoming", "business", target, 1), row
    assert row['status'] == 'active' and type(row['instance_id']) is int and row['instance_id'] > 0
    assert row["message_types"] == ["Object", "Primitive", "Null"], row
    direct = completed(view="full", target=target, message_type="Null")
    assert direct["routes"] == [target]
    item, = direct["handlers"]
    assert set(item) == common | {"contract"}, item
    assert all(item[k] == row[k] for k in common), item
    assert direct == {"count": 1, "description": row["description"], "routes": [target], "handlers": [item]}
    assert set(item["contract"]) == {"name", "purpose", "version", "messages"}, item
    assert (item["contract"]["purpose"], item["contract"]["version"]) == (
        "Kernel Lab synthetic contract checks", 1), item
    assert item["contract"]["name"] == "incoming"
    msgs = item["contract"]["messages"]
    assert {r["message_type"] for r in msgs} == {"Object", "Primitive", "Null"}, direct
    assert next(r["example"]["data"] for r in msgs if r["message_type"] == "Null") is None
    narrow = cli("--view", "full", "--target", target, "--message-type", "Null")
    assert narrow["routes"] == [target]
    assert [r["message_type"] for r in narrow["handlers"][0]["contract"]["messages"]] == ["Null"], narrow
    for filters in ({"domain": "Provider", "target": target}, {"handler": "outgoing", "target": target},
                    {"message_type": "null", "target": target}):
        empty = completed(**filters)
        assert empty["count"] == 0 and empty["routes"] == empty["handlers"] == [], empty

    builtin = completed(view="directory", scope="builtin")
    assert "kernel.registry" in builtin["routes"] and target not in builtin["routes"], builtin
    assert all(row["kind"] == "builtin" and "instance_id" not in row for row in builtin["handlers"])
    mixed = completed(view="directory", scope="all")
    assert set(builtin["routes"]) < set(mixed["routes"]) and target in mixed["routes"], mixed

    for filters, expected in (({"view": "short"}, "invalid_handler_view"),
                              ({"scope": "unknown"}, "invalid_handler_scope"),
                              ({"domain": 2}, "invalid_handler_filter"),
                              ({"include_inactive": "false"}, "invalid_handler_filter")):
        result = sdk(**filters)
        assert result["status"] == "contract_invalid" and result["data"]["error"] == expected, result

    assert jsonl(lab.root / "entered.jsonl") == [], "discovery executed a business example"
    r = require(lab.call(target, "Primitive", 7), "completed")
    assert r["data"] == {"echo": 7}
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (r["message_id"],)) == [("completed",)]
    lab.save(lab.root / "sdk-discovery.json", {"directory": selected, "full": direct,
                                              "positive_call_id": r["message_id"]})
    assert jsonl(lab.root / "entered.jsonl") == [{"id": r["message_id"], "type": "Primitive", "value": 7}]
    return {"sdk_full_message_count": len(msgs), "cli_narrowed_message_count": 1,
            "scopes": ["business", "builtin", "all"], "empty_filters": 3, "invalid_filters": 4}
