"""Observe ordinary unterminated diagnostic lines at actual stream EOF."""
from collections import Counter
from pathlib import Path
import json
import sys
from oracles.ledger import executions, query
from scenarios.common import require
from scenarios.cases.log_mode_isolation import wait_for

CASE = {"id": "subprocess_final_line_eof", "title": "Final non-newline diagnostic lines are attributed at stream EOF",
        "families": ["A06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/eof_log_probe.py",
                    "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/log_mode_isolation.py"]}

def run(lab):
    lab.attach("worker0")
    spec = lab.root / "eoflogger.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/eof_log_probe.py"
    lab.save(spec, {"domain_id": "eoflogger", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("eoflogger")
    wait_for(lambda: lab.ctl("handlers", "--target", "eoflogger.emit", "--json")[1]
             .get("data", {}).get("count") == 1, "diagnostic fixture ready")
    before = require(lab.echo("before-eof"), "completed")
    emit = require(lab.call("eoflogger.emit", "Emit", {}), "completed")
    assert emit["data"] == {"closed": ["stdout", "stderr"]}
    closures = json.loads((lab.root / "diagnostic-stream-close.json").read_text(encoding="utf-8"))
    assert [x["stream"] for x in closures] == ["stdout", "stderr"]
    for x in closures:
        body = bytes.fromhex(x["body_hex"])
        assert body.endswith(b"-tail") and not body.endswith(b"\n") and len(body) == x["bytes"] and x["closed"]
    after = require(lab.echo("after-eof"), "completed")
    def records():
        return query(lab.db, "SELECT source_domain,layer,level,message FROM hub_logs WHERE message LIKE 'lab-eof-%'")
    wait_for(lambda: len(records()) >= 4, "complete and trailing fragments persisted")
    expected = Counter(("eoflogger", "SUBPROCESS", level, f"lab-eof-{label}-{part}")
                       for label, level in (("stdout", "INFO"), ("stderr", "WARNING")) for part in ("complete", "tail"))
    observed = records()
    assert Counter(observed) == expected, observed
    assert [x["message_id"] for x in executions(lab.root)] == [before["message_id"], after["message_id"]]
    audits = query(lab.db, "SELECT message_id,target,status FROM audit")
    assert set(audits) == {(x["message_id"], x["target"], "completed") for x in (before, emit, after)}
    lab.save(lab.root / "diagnostic-eof-proof.json", {"logs": observed, "calls": [before, emit, after]})
    return {"streams_closed": 2, "full_lines": 2, "final_fragments": 2, "business_audits": 3}
