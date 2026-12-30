"""Verify that declared JSON value classes reach the actual handler intact."""
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {"id": "typed_json_delivery", "title": "Admitted JSON values reach the Python handler without coercion",
        "families": ["B05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/typed_json_probe.py", "oracles/ledger.py",
                    "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py"]}

VALUES = [{"label": "sample", "count": 2}, 23, None, "sample"]

def run(lab):
    name = "typedjson"
    target = name + ".echo"
    source = Path(__file__).resolve().parents[2] / "domains/python/typed_json_probe.py"
    spec = lab.root / "typed-spec.json"
    lab.save(spec, {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(source), name, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0 and reply["ok"], reply
    lab.names.add(name)

    def registered():
        rc, reply = lab.ctl("handlers", "--domain", name, "--view", "full", "--json")
        return rc == 0 and reply["ok"] and any(item["handler"] == "echo" for item in reply["data"]["handlers"])

    wait_for(registered, "typed JSON handler registered")
    records = []
    for value in VALUES:
        reply = require(lab.call(target, "Echo", value), "completed")
        assert type(reply["data"]) is type(value) and reply["data"] == value, reply
        uid = reply["message_id"]
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (uid,)) == [
            (target, "completed")]
        records.append({"id": uid, "value": value})
    assert len({r["id"] for r in records}) == len(VALUES)
    entries = jsonl(lab.root / "typed.jsonl")
    assert entries == records and [type(e["value"]) for e in entries] == [type(v) for v in VALUES]
    return {"entries": entries}
