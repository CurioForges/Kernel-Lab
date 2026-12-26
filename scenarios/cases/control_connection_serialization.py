"""Ordinary authorized CLI control connection contention, then explicit fresh query."""
from contextlib import ExitStack
import json
import subprocess
import sys
import time

from oracles.ledger import query, snapshot
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id": "control_connection_serialization",
    "title": "One active native control connection and fresh authorized query after release",
    "families": ["K07"], "scope": "partial family sample", "platforms": ["windows", "linux"],
    "sources": ["controller/lab.py", "domains/python/rolling_contract_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}

def run(lab):
    def listing():
        rc, reply = lab.ctl("list")
        assert rc == 0 and reply["ok"], reply
        row, = reply["data"]["domains"]
        assert row["domain_id"] == "worker"
        return row

    rc, attached = lab.ctl("attach", "--spec", spec(lab, "old"))
    assert rc == 0 and attached["ok"], attached
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1].get("data", {}).get("count") == 1,
             "old worker route ready")
    old = listing()
    before = require(lab.call("worker.work", "Work", {"legacy": "pre"}), "completed")
    assert before["data"] == {"old_result": "pre"} and has_running_pid(old["pid"])
    gate = lab.root / "candidate-ready"
    at_start = lab.root / "candidate-at-start"

    def spawn(stack, label, *args):
        out = stack.enter_context((lab.root / (label + ".json")).open("wb"))
        err = stack.enter_context((lab.root / (label + ".stderr")).open("wb"))
        p = subprocess.Popen([str(lab.args.kernel), "control", *args, "--pipe", lab.pipe],
                             cwd=lab.root, env=lab.env, stdout=out, stderr=err,
                             **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}))
        def reap():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
        stack.callback(reap)
        return p

    with ExitStack() as stack:
        first = spawn(stack, "first-control", "update", "worker", "--spec", spec(lab, "new"))
        try:
            wait_for(at_start.exists, "ordinary candidate start gate")
            assert first.poll() is None and not gate.exists() and has_running_pid(old["pid"])
            second = spawn(stack, "second-control", "list")
            t0 = time.monotonic()
            try:
                during_rc = second.wait(timeout=2)
            except subprocess.TimeoutExpired:
                during_rc = None
            during = {"first_pending": first.poll() is None, "gate_present": gate.exists(),
                      "old_pid_alive": has_running_pid(old["pid"]), "second_exit": during_rc,
                      "second_window_s": time.monotonic()-t0,
                      "second_stdout_bytes": (lab.root / "second-control.json").stat().st_size}
            lab.save(lab.root / "control-contention.json", during)
            assert during["first_pending"] and not during["gate_present"] and during["old_pid_alive"], during
        finally:
            gate.touch()
        first_rc = first.wait(timeout=10)
        second_rc = second.wait(timeout=10)
    assert first_rc == 0
    update = json.loads((lab.root / "first-control.json").read_bytes())
    assert update["ok"] and update["data"]["old_pid"] == old["pid"]
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1].get("data", {}).get("count") == 1,
             "new worker route ready")
    new = listing()
    assert new["pid"] != old["pid"] and new["pid"] == update["data"]["new_pid"]
    assert wait_for(lambda: not has_running_pid(old["pid"]), "old process exited")
    assert has_running_pid(new["pid"])
    after = require(lab.call("worker.work", "Work", {"current": "post"}), "completed")
    assert after["data"] == {"new_result": "post"}
    ids = [before["message_id"], after["message_id"]]
    assert len(set(ids)) == 2
    audit = query(lab.db, "SELECT message_id,target,status,data FROM audit WHERE target='worker.work' ORDER BY created_at,message_id")
    assert {r[0]: (r[1], r[2], json.loads(r[3])) for r in audit} == {
        ids[0]: ("worker.work", "completed", before["data"]), ids[1]: ("worker.work", "completed", after["data"])}
    final = {"first_rc": first_rc, "second_rc": second_rc, "old": old, "new": new, "update": update,
             "business_ids": ids}
    lab.save(lab.root / "control-after-release.json", final)
    assert during_rc != 0 and not during["second_stdout_bytes"], during
    assert second_rc != 0 and not (lab.root / "second-control.json").read_bytes(), final
    assert (lab.root / "second-control.stderr").read_bytes(), "explicit second CLI transport diagnostic missing"
    s = snapshot(lab.db)
    assert s["live"] == s["outbox"] == 0
    return {"first": "completed_after_release", "second_exit": second_rc,
            "fresh_query": True, "control": ids}
