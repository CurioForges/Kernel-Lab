"""Qualify simple local references and an acyclic shared reference."""
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {"id": "schema_local_references", "title": "Local schema references register and preserve legal input",
        "families": ["B04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/schema_local_ref_probe.py", "oracles/ledger.py",
                    "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py"]}


def run(lab):
    name = "schemafixtures"
    source = Path(__file__).resolve().parents[2] / "domains/python/schema_local_ref_probe.py"
    ref = {"$ref": "#/$defs/value"}
    plan = {"baseline": {"type": "integer"},
            "literal": {"$defs": {"value": {"type": "integer"}}, **ref},
            "dag": {"$defs": {"value": {"type": "integer"},
                              "left": {**ref}, "right": {**ref}},
                    "allOf": [{"$ref": "#/$defs/left"}, {"$ref": "#/$defs/right"}]}}
    lab.save(lab.root / "variants.json", plan)
    spec = lab.root / "schema-spec.json"
    lab.save(spec, {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(source), name, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, response = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0 and response["ok"], response
    lab.names.add(name)

    def catalog():
        code, reply = lab.ctl("handlers", "--domain", name, "--view", "full", "--json")
        assert code == 0 and reply["ok"], reply
        return {item["handler"]: item for item in reply["data"]["handlers"]}

    wait_for(lambda: catalog().keys() == plan.keys(), "all local reference contracts registered")
    rows, evidence = catalog(), []
    for variant, schema in plan.items():
        msg, = rows[variant]["contract"]["messages"]
        assert msg["data_schema"] == schema, msg
        assert msg["example"] == {"params": {}, "data": 7, "result": 7}, msg
        target = f"{name}.{variant}"
        call = require(lab.call(target, "Count", 7), "completed")
        assert call["data"] == 7, call
        uid = call["message_id"]
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (uid,)) == [
            (target, "completed")]
        evidence.append({"id": uid, "variant": variant, "value": 7})
    assert len({e["id"] for e in evidence}) == 3
    assert jsonl(lab.root / "entered.jsonl") == evidence
    return {"cases": evidence, "registered_schemas": plan, "example": 7}
