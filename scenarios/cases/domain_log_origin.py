"""Verify actual emitting domains independently of the identical log bodies."""
from collections import Counter
import json
from pathlib import Path
import sys
from oracles.ledger import jsonl, query
from scenarios.cases.log_mode_isolation import attach, wait_for
from scenarios.common import require

CASE = {
    "id": "domain_log_origin", "title": "Identical log text retains the actual emitting domain",
    "families": ["A04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_origin_probe.py", "domains/python/log_mode_probe.py",
                "oracles/ledger.py", "scenarios/cases/log_mode_isolation.py", "scenarios/common.py"],
}
ROLES = ("originfirst", "originsecond")
PREFIX = "lab-mode-check-shared-"
INPUTS = {"structured_log": ("structured", "INFO", "DOMAIN"),
          "stdout": ("stdout", "INFO", "SUBPROCESS"), "stderr": ("stderr", "WARNING", "SUBPROCESS")}

def run(lab):
    attach(lab, "listener", "history")
    wait_for((lab.root / "listener-subscribed").exists, "listener subscribed")
    fixture = Path(__file__).resolve().parents[2] / "domains/python/log_origin_probe.py"
    receipts = {}
    for role in ROLES:
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                       "args": [str(fixture), role, str(lab.root)],
                       "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, out = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and out["ok"], out
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".emit", "--json")[1]
                 .get("data", {}).get("count") == 1, role + " log fixture")
        rep = require(lab.call(role + ".emit", "Emit", {}), "completed")
        assert rep["data"] == {"domain": role} and rep["message_id"], rep
        receipts[role] = rep["message_id"]
        assert json.loads((lab.root / (role + "-origin.json")).read_bytes()) == {
            "domain": role, "message_id": rep["message_id"]}
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (rep["message_id"],)) == [
            (role + ".emit", "completed")]
    assert len(set(receipts.values())) == 2

    def history():
        return query(lab.db, "SELECT message,source_domain,level,layer FROM hub_logs WHERE message LIKE ?",
                     (PREFIX + "%",))

    def live():
        try:
            return jsonl(lab.root / "live-logs.jsonl")
        except ValueError:
            return []

    def keyed(rows):
        return Counter((r["message"], r["source_domain"], r["level"], r["layer"]) for r in rows)

    expected = Counter((PREFIX + body, role, level, layer) for role in ROLES for body, level, layer in INPUTS.values())
    wait_for(lambda: len(live()) >= 6 and len(history()) >= 6, "origin rows reached history and live")
    public = require(lab.call("listener.history", "History", {}), "completed")["data"]
    assert public["total"] == 6 and not public["has_more"], public
    assert keyed(live()) == keyed(public["logs"]) == Counter(history()) == expected
    return {"sources": receipts, "inputs": list(INPUTS), "rows": 6, "matching_live_public_and_disk": True}
