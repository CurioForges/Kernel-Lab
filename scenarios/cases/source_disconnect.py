"""Delivered work remains owned by the target when the sending domain detaches."""
import json
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "source_disconnect", "title": "Source detaches before gated target completes",
    "families": ["C09", "D02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def eventually(fn, description, limit=10):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(0.04)
    raise RuntimeError(f"fixture deadline: {description}")


def attach(lab, role, handler, generation):
    spec = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(Path(__file__).resolve().parents[2] / "domains/python/disconnect_probe.py"),
                     role, generation, str(lab.root)],
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    path = lab.root / f"{role}-{generation}.json"
    lab.save(path, spec)
    result = lab.ctl("attach", "--spec", str(path))
    if result[0] != 0:
        raise RuntimeError(f"fixture attach failed: {role}")
    lab.names.add(role)
    route = f"{role}.{handler}"
    eventually(lambda: route_count(lab, route) == 1, f"{route} registered")
    return result[1]["data"]["pid"]


def route_count(lab, name):
    rc, result = lab.ctl("handlers", "--target", name, "--json")
    if rc != 0:
        raise RuntimeError("handler probe failed")
    return result["data"]["count"]


def run(lab):
    source_pid = attach(lab, "source", "begin", "original")
    target_pid = attach(lab, "target", "finish", "stable")
    assert source_pid != target_pid and has_running_pid(source_pid) and has_running_pid(target_pid)
    entered = lab.root / "target-stable-entered.jsonl"
    effect = lab.root / "target-stable-effect.jsonl"
    with (lab.root / "source-call.log").open("wb") as out:
        args = lab.call_args("source.begin", "Begin", {})
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        caller = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root,
                                  env=lab.env, stdout=out, stderr=out, creationflags=flags)
        try:
            mid = eventually(lambda: next((r["message_id"] for r in jsonl(entered)), None), "target entered")
            eventually(lambda: [r[0] for r in state(lab.db, mid)["live"]] == ["started"],
                       "Started persisted")
            before = state(lab.db, mid)
            assert len(before["outbox"]) == 1 and not before["audit"] and not effect.exists()
            rc, detach = lab.ctl("detach", "source")
            if rc != 0:
                raise RuntimeError(f"source detach did not complete: {detach}")
            lab.names.remove("source")
            eventually(lambda: route_count(lab, "source.begin") == 0, "source route removed")
            eventually(lambda: not has_running_pid(source_pid), "native source process exited")
            assert has_running_pid(target_pid) and route_count(lab, "target.finish") == 1
            after_detach = state(lab.db, mid)
            lab.save(lab.root / "source-disconnect-checks.json",
                     {"message_id": mid, "source_detached": True, "effect_before_release": effect.exists(),
                      "source_pid": source_pid, "target_pid": target_pid,
                      "native_source_exited": True, "native_target_alive": True,
                      "live_after_detach": [r[0] for r in after_detach["live"]],
                      "terminal_after_detach": after_detach["audit"]})
            assert not effect.exists() and after_detach == before, "source detach changed delivered target work"

            (lab.root / "release-worker").touch(exist_ok=False)
            deadline = time.monotonic() + 10
            rows = []
            while time.monotonic() < deadline:
                rows = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
                if rows:
                    break
                time.sleep(0.04)
            assert len(rows) == 1 and rows[0][0] == "completed", rows
            assert json.loads(rows[0][1]) == {"effect": "done"}, rows
            assert jsonl(entered) == jsonl(effect) == [{"message_id": mid}], (jsonl(entered), jsonl(effect))
            assert has_running_pid(target_pid) and route_count(lab, "target.finish") == 1
            final = state(lab.db, mid)
            assert not final["live"] and not final["outbox"], final
            caller.wait(timeout=10)
            assert caller.returncode != 0, "controller caller was told the detached source completed"
            ledger = snapshot(lab.db)
            assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
            return {"source_detached_before_release": True, "effect_count": 1, "message_id": mid,
                    "target_terminal": rows, "source_cli_returncode": caller.returncode, "ledger": ledger}
        finally:
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)
