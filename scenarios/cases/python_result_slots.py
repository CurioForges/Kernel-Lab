"""Independent business audit plus public Python SDK wait/result ownership."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "python_result_slots", "title": "Python result slots survive local timeout and return to baseline",
    "families": ["L03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/result_slot_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
MODES = (("request", False), ("request", True), ("manual", False), ("manual", True),
         ("parallel", False), ("in_use", False), ("timeout", False), ("forget", False))


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/result_slot_probe.py"
    for role, route in (("target", "work"), ("source", "test")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + route, "--json")[1]
                 .get("data", {}).get("count"), role + " ready")
    ids = set()
    cases = []
    executions = []
    for mode, fail in MODES:
        label = f"{mode}-{'bad' if fail else 'ok'}"
        result = require(lab.call("source.test", "Test", {"case": label, "mode": mode, "fail": fail}),
                         "completed")["data"]
        ident = json.loads((lab.root / (label + "-entered.json")).read_text(encoding="utf8"))
        mid = ident["id"]
        status, data = ("execution_failed" if fail else "completed"), {"label": label, "accept": not fail}
        assert mid not in ids and ident["label"] == label
        ids.add(mid)
        executions.append(ident)
        assert result["expected"] == {"id": mid, "status": status, "data": data}
        assert result["slots_before"] == result["slots_after"] == 0
        assert result["local"] == {"in_use": ["result_in_use"], "timeout": ["timeout"],
                                   "forget": ["forgotten"]}.get(mode, [])
        assert result["consumers"] == {"parallel": 2, "in_use": 2, "forget": 0}.get(mode, 1)
        rows = query(lab.db, "SELECT source_domain,target,status,data FROM audit WHERE message_id=?", (mid,))
        assert len(rows) == 1 and (*rows[0][:3], json.loads(rows[0][3])) == ("source", "target.work", status, data)
        assert not query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))
        assert not query(lab.db, "SELECT delivery_id FROM kernel_outbox WHERE delivery_id=?", (mid,))
        cases.append({"mode": mode, "business": status, "local": result["local"],
                      "consumers": result["consumers"], "slots_after": result["slots_after"]})
    assert jsonl(lab.root / "result-target-executions.jsonl") == executions
    return {"cases": cases, "verified_unique_terminal_rows": len(ids), "sdk": "python"}
