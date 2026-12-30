"""Check actual SDK versioned registration, full discovery and typed dispatch."""
import sys
from pathlib import Path
from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {"id": "registration_typed_discovery", "title": "Versioned full discovery matches real typed handler execution",
        "families": ["B01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/typed_discovery_probe.py", "oracles/ledger.py",
                    "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py",
                    "scenarios/cases/candidate_startup_rejections.py"]}


def run(lab):
    domain = "typedlab"
    probe = Path(__file__).resolve().parents[2] / "domains/python/typed_discovery_probe.py"
    runs, effects = [], []

    def catalog():
        rc, reply = lab.ctl("handlers", "--domain", domain, "--view", "full", "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]["handlers"]

    phases = [(1, {"primary": ["First"]}),
              (2, {"primary": ["First", "Second"], "aux": ["Aux"]}),
              (3, {"primary": ["First", "Second"], "aux": ["Aux", "Extra"]})]
    rejected = []
    for version, schema in phases:
        spec = lab.root / f"typed-{version}.json"
        lab.save(spec, {"domain_id": domain, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(probe), domain, str(version), str(lab.root)],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, out = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and out["ok"], out
        lab.names.add(domain)
        pid = out["data"]["pid"]
        wait_for(lambda: len(catalog()) == len(schema), "full typed catalog")
        rows = {row["handler"]: row for row in catalog()}
        assert rows.keys() == schema.keys() and has_running_pid(pid)
        instances = {}
        for handler, kinds in schema.items():
            row = rows[handler]
            target = domain + "." + handler
            assert row["target"] == target and row["status"] == "active"
            instances[handler] = row["instance_id"]
            expected = []
            for kind in kinds:
                data = {"token": kind}
                result = {"handler": handler, "kind": kind, "version": version}
                expected.append({"message_type": kind, "params_schema": {"const": {}},
                                 "data_schema": {"const": data}, "result_schema": {"const": result},
                                 "example": {"params": {}, "data": data, "result": result}})
                response = require(lab.call(target, kind, data), "completed")
                assert response["data"] == result
                effects.append({"id": response["message_id"], "data": data, "result": result})
                assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?",
                             (response["message_id"],)) == [(target, "completed")]
            assert row["contract"] == {"name": handler, "purpose": f"{handler} fixture v{version}",
                                       "version": version, "messages": expected}, row
        wrong = {2: [("primary", "Aux")], 3: [("primary", "Extra"), ("aux", "Second")]}
        for handler, kind in wrong.get(version, ()):
            target = domain + "." + handler
            reply = require(lab.call(target, kind, {"token": kind}), "contract_invalid")
            assert reply["data"]["error"] == "unsupported_handler_message_type", reply
            ident = reply["message_id"]
            assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?",
                         (ident,)) == [(target, "contract_invalid")]
            rejected.append(ident)
        runs.append({"version": version, "instances": instances, "pid": pid})
        if version != phases[-1][0]:
            rc, out = lab.ctl("detach", domain)
            assert rc == 0 and out["data"]["was_running"], out
            lab.names.remove(domain)
            wait_for(lambda: not has_running_pid(pid), "former version exited")
            assert not catalog()
    assert len({r["instances"]["primary"] for r in runs}) == len(phases)
    assert jsonl(lab.root / "entered.jsonl") == effects
    passed = {row["id"] for row in effects}
    assert len(effects) == len(passed) == 8
    assert len(set(rejected)) == 3 and not passed.intersection(rejected)
    return {"registrations": runs, "effects": effects, "wrong_handler_type_rejected": True}
