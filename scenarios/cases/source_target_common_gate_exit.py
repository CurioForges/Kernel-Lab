"""Verify both durable obligations converge after two gated domain self-exits."""
from pathlib import Path
import json
import subprocess
import sys
import time

from oracles.ledger import snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "source_target_common_gate_exit", "title": "Source and target exit from one gate with Started requests",
    "families": ["C11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/common_gate_exit_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/source_disconnect.py", "scenarios/common.py", "scenarios/recovery_fixture.py"],
}


def run(lab):
    lab.attach("worker0")
    before = require(lab.echo("paired-exit-before"), "completed")["message_id"]
    script = Path(__file__).resolve().parents[2] / "domains/python/common_gate_exit_probe.py"
    pids = {}
    routes = {"target": "target.finish", "source": "source.begin"}
    for role, route in routes.items():
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                       "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"domain attach failed: {reply}")
        lab.names.add(role)
        pids[role] = reply["data"]["pid"]
        eventually(lambda: route_count(lab, route) == 1, route + " active")
    args = lab.call_args("source.begin", "Begin", {})
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    cli = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env, text=True,
                           encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    try:
        def read_armed(role):
            path = lab.root / (role + ".armed")
            return path.read_text(encoding="utf-8") if path.is_file() else None

        mids = {role: eventually(lambda: read_armed(role), role + " gate armed") for role in routes}
        assert len(set(mids.values())) == 2
        def both_started():
            rows = {role: state(lab.db, mid) for role, mid in mids.items()}
            return all([x[0] for x in row["live"]] == ["started"] and len(row["outbox"]) == 1 and not row["audit"]
                       for row in rows.values())
        eventually(both_started, "both actual Started deliveries before common exit")
        assert all(has_running_pid(pid) for pid in pids.values()) and cli.poll() is None
        (lab.root / "exit-both").touch(exist_ok=False)
        opened = time.monotonic_ns()
        stdout, _ = cli.communicate(timeout=15)
        outer = require((cli.returncode, json.loads(stdout)), "execution_failed")
        assert outer["message_id"] == mids["source"]
        assert outer["data"]["execution_outcome"] == "unknown"
        eventually(lambda: all(not has_running_pid(pid) for pid in pids.values()), "both child processes gone")
        eventually(lambda: all(route_count(lab, route) == 0 for route in routes.values()), "both routes removed")
        terminal = {}
        for role, mid in mids.items():
            row = eventually(lambda: (r if (r := state(lab.db, mid))["audit"] else None), role + " terminal")
            assert row["live"] == row["outbox"] == [] and len(row["audit"]) == 1
            status, data = row["audit"][0]
            value = json.loads(data)
            assert status == "execution_failed" and value["execution_outcome"] == "unknown", (role, row)
            terminal[role] = {"message_id": mid, "status": status, "details": value}
        after = require(lab.echo("paired-exit-after"), "completed")["message_id"]
        assert before != after and lab.p.poll() is None
        snap = snapshot(lab.db)
        assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
        return {"common_exit_gate_ns": opened, "both_started_before_release": True,
                "processes_gone": 2, "routes_removed": 2, "terminal": terminal,
                "unrelated_controls": [before, after]}
    finally:
        if cli.poll() is None:
            cli.kill()
            cli.communicate(timeout=5)
