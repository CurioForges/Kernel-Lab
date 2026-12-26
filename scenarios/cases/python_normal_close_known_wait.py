"""Distinguish the actual SDK waiter outcome from normal event-loop teardown."""
import json
import sys
import time
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.recovery_fixture import state

CASE = {"id": "python_normal_close_known_wait", "title": "Actual Python known-ID waiter at normal SDK shutdown",
        "families": ["L05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/normal_close_known_wait_probe.py",
                    "domains/python/disconnect_probe.py", "oracles/ledger.py", "scenarios/common.py",
                    "scenarios/cases/source_disconnect.py", "scenarios/cases/candidate_startup_rejections.py",
                    "scenarios/recovery_fixture.py"]}


def run(lab):
    target_pid = attach(lab, "target", "finish", "stable")
    script = Path(__file__).resolve().parents[2] / "domains/python/normal_close_known_wait_probe.py"
    spec = lab.root / "source.json"
    lab.save(spec, {"domain_id": "source", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, attached = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, attached
    lab.names.add("source")
    source_pid = attached["data"]["pid"]
    eventually(lambda: route_count(lab, "source.submit") == 1, "source ready")

    def read(name):
        path = lab.root / (name + ".json")
        return eventually(lambda: path.exists() and json.loads(path.read_bytes()), name, limit=8)

    outer = require(lab.call("source.submit", "Submit", {}), "completed")
    mid = outer["data"]["id"]
    entry = read("wait-entry")
    assert entry["id"] == mid and entry["stats"]["results"] == 1
    eventually(lambda: [r[0] for r in state(lab.db, mid)["live"]] == ["started"], "known child Started")
    before = state(lab.db, mid)
    assert len(before["outbox"]) == 1 and not before["audit"]
    assert jsonl(lab.root / "target-stable-entered.jsonl") == [{"message_id": mid}]
    assert not (lab.root / "target-stable-effect.jsonl").exists()
    assert not (lab.root / "wait-ended.json").exists()
    assert has_running_pid(source_pid) and has_running_pid(target_pid)
    lab.save(lab.root / "before-close.json", {"state": before, "outer": outer,
              "source_pid": source_pid, "target_pid": target_pid})
    t = time.monotonic()
    (lab.root / "go-close").touch(exist_ok=False)
    request, callback, returned, observed = (read(n) for n in ("close-request", "close-callback",
                                                               "run-return", "before-loop-exit"))
    assert [r["status"] for r in request["stages"]] == ["sent", "received", "started"]
    assert request["stages"] == observed["stages"] and all(r["message_id"] == mid for r in request["stages"])
    assert entry["ns"] < request["ns"] <= callback["ns"] <= returned["ns"] <= observed["ns"]
    eventually(lambda: not has_running_pid(source_pid) and route_count(lab, "source.submit") == 0,
               "normal source exit", limit=8)
    elapsed = time.monotonic() - t
    lab.names.discard("source")
    ended = read("wait-ended")
    still = state(lab.db, mid)
    assert still == before and has_running_pid(target_pid)
    assert not (lab.root / "target-stable-effect.jsonl").exists()
    lab.save(lab.root / "close-observation.json", {"request": request, "callback": callback, "returned": returned,
              "before_loop_exit": observed, "wait_ended": ended, "source_exited": True,
              "elapsed_s": elapsed, "peer_state": still})
    (lab.root / "release-worker").touch(exist_ok=False)
    rows = eventually(lambda: state(lab.db, mid)["audit"], "peer completes independently")
    assert len(rows) == 1 and rows[0][0] == "completed" and json.loads(rows[0][1]) == {"effect": "done"}
    tail = require(lab.call("target.finish", "Finish", {}), "completed")
    assert jsonl(lab.root / "target-stable-effect.jsonl") == [{"message_id": mid}, {"message_id": tail["message_id"]}]
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0
    assert query(lab.db, "SELECT message_id,status FROM audit ORDER BY id") and len(query(lab.db, "SELECT message_id FROM audit")) == 3
    lab.save(lab.root / "peer-authority.json", {"child": mid, "state": state(lab.db, mid), "control": tail})
    # A teardown-driven cancellation is not an authoritative SDK transport-closed outcome.
    assert observed["done"] and ended["kind"] == "sdk_error" and ended["status"] == "transport_closed", (
        "normal SDK close did not resolve known-ID waiter before event-loop teardown", observed, ended)
    assert ended["id"] == mid and ended["ns"] <= observed["ns"]
    return {"wait": "transport_closed", "peer_completed": True, "independent_control": tail["message_id"]}
