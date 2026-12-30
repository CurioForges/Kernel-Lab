"""Prove ordinary JSON stdout and stderr are logs rather than business operations."""
from collections import Counter
import json
from pathlib import Path
import sys

from oracles.ledger import executions, query
from scenarios.cases.log_mode_isolation import wait_for
from scenarios.common import require

CASE = {
    "id": "subprocess_json_diagnostics",
    "title": "JSON diagnostics retain their exact stdout and stderr log attribution",
    "families": ["A06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/json_log_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/log_mode_isolation.py"],
}


def run(lab):
    lab.attach("worker0")
    spec = lab.root / "jsonlogger.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/json_log_probe.py"
    lab.save(spec, {"domain_id": "jsonlogger", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("jsonlogger")
    wait_for(lambda: lab.ctl("handlers", "--target", "jsonlogger.emit", "--json")[1]
             .get("data", {}).get("count") == 1, "JSON logger Ready")
    before = require(lab.echo("before-json-logs"), "completed")
    emitted = require(lab.call("jsonlogger.emit", "Emit", {}), "completed")
    assert emitted["data"] == {"lines": 24}
    after = require(lab.echo("after-json-logs"), "completed")

    def records():
        return query(lab.db, "SELECT source_domain, layer, level, message FROM hub_logs WHERE message LIKE ?",
                     ("%lab-json-diag-%",))

    wait_for(lambda: len(records()) >= 24, "24 diagnostics reach log history")
    expected = Counter(("jsonlogger", "SUBPROCESS", level,
                        json.dumps({"marker": f"lab-json-diag-{channel}-{i:02}", "sample": i}))
                       for channel, level in (("out", "INFO"), ("err", "WARNING")) for i in range(12))
    assert Counter(records()) == expected
    assert [x["message_id"] for x in executions(lab.root)] == [before["message_id"], after["message_id"]]
    audit = query(lab.db, "SELECT message_id,target,status FROM audit WHERE target IN (?,?)",
                  ("worker0.echo", "jsonlogger.emit"))
    assert set(audit) == {(r["message_id"], target, "completed") for r, target
                          in ((before, "worker0.echo"), (emitted, "jsonlogger.emit"), (after, "worker0.echo"))}
    return {"stdout_json": 12, "stderr_json": 12, "business_terminals": len(audit)}
