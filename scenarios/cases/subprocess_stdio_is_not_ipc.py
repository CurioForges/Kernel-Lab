"""Separate subprocess logging bytes from actual business delivery on both platforms."""
import json
import sys
import time
from collections import Counter
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.common import require

CASE = {
    "id": "subprocess_stdio_is_not_ipc", "title": "Subprocess JSON and malformed bytes remain logs, not business frames",
    "families": ["A06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/subprocess_stdio_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0")
    path = lab.root / "noisy.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/subprocess_stdio_probe.py"
    lab.save(path, {"domain_id": "noisy", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"noisy fixture attach failed: {reply}")
    lab.names.add("noisy")
    end = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", "noisy.write", "--json")[1].get("data", {}).get("count"):
        if time.monotonic() >= end:
            raise RuntimeError("noisy fixture did not register")
        time.sleep(.03)

    for ident in ("before-stdio",):
        require(lab.echo(ident), "completed")
    assert require(lab.call("noisy.write", "Write", {}), "completed")["data"] == {"lines": 244}
    require(lab.echo("after-stdio"), "completed")
    end = time.monotonic() + 15
    records = []
    while time.monotonic() < end:
        records = query(lab.db, "SELECT source_domain,layer,level,message FROM hub_logs WHERE message LIKE ?",
                        ("%lab-stdio-%",))
        if len(records) >= 244:
            break
        time.sleep(.08)
    if len(records) < 244:
        raise RuntimeError("subprocess log import did not reach the fixture emission barrier")
    expected = Counter()
    for label, level in (("out", "INFO"), ("err", "WARNING")):
        for i in range(120):
            expected[("noisy", "SUBPROCESS", level, f"lab-stdio-{label}-{i:03d}")] += 1
        expected[("noisy", "SUBPROCESS", level, f"lab-stdio-{label}-malformed: {{�")] += 1
        expected[("noisy", "SUBPROCESS", level, f"lab-stdio-{label}-end")] += 1
    observed = Counter((source, layer, level, json.loads(message)["marker"] if message.startswith("{") else message)
                       for source, layer, level, message in records)
    assert observed == expected
    assert [row["id"] for row in executions(lab.root)] == ["before-stdio", "after-stdio"]
    assert query(lab.db, "SELECT count(*) FROM audit WHERE target='worker0.echo'") == [(2,)]
    return {"stdout_and_stderr_lines": len(records), "syntactically_valid_protocol_like_logs": 120,
            "lossy_invalid_utf8_logs": 2, "real_business_deliveries": 2}
