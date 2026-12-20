"""A gated update of one domain must not block detaching another domain."""
from contextlib import ExitStack
import json
import subprocess
import sys
import time

from oracles.ledger import query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.common import require

CASE = {
    "id": "supervisor_distinct_domains_overlap",
    "title": "Detach a second domain while a rolling update is held before Ready",
    "families": ["J07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_contract_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    target = "worker.work"
    peer = "worker0.echo"
    def cli(*args):
        return lab.cli("control", *args, "--pipe", lab.pipe, timeout=4)

    def route(name):
        rc, receipt = cli("handlers", "--target", name, "--json")
        assert rc == 0, receipt
        return receipt["data"]["handlers"]

    def pid(name):
        rc, receipt = cli("list")
        assert rc == 0, receipt
        rows = [r for r in receipt["data"]["domains"] if r["domain_id"] == name]
        assert len(rows) == 1, rows
        return rows[0]["pid"]

    def prove_call(name, kind, data, expected):
        reply = require(lab.cli(*lab.call_args(name, kind, data), timeout=4), "completed")
        assert reply["data"] == expected
        mid = reply["message_id"]
        [(target_, status, value)] = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (mid,))
        assert (target_, status, json.loads(value)) == (name, "completed", expected)
        return mid

    assert cli("attach", "--spec", spec(lab, "old"))[0] == 0
    lab.names.add("worker")
    lab.attach("worker0")
    a, = wait_for(lambda: route(target), "first route")
    b, = wait_for(lambda: route(peer), "peer route")
    old_pid, peer_pid = pid("worker"), pid("worker0")
    assert old_pid != peer_pid and all(map(has_running_pid, (old_pid, peer_pid)))
    gate = lab.root / "candidate-ready"
    started = lab.root / "candidate-at-start"
    def spawn(stack, label, *args):
        out = stack.enter_context((lab.root / (label + ".json")).open("wb"))
        err = stack.enter_context((lab.root / (label + ".stderr")).open("wb"))
        proc = subprocess.Popen([str(lab.args.kernel), "control", *args, "--pipe", lab.pipe],
                                cwd=lab.root, env=lab.env, stdout=out, stderr=err,
                                **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}))
        def reap():
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=4)
        stack.callback(reap)
        return proc

    with ExitStack() as s:
        p = spawn(s, "update", "update", "worker", "--spec", spec(lab, "new"))
        try:
            wait_for(started.exists, "candidate is inside its start gate", seconds=5)
            assert p.poll() is None and not gate.exists()
            d = spawn(s, "peer-detach", "detach", "worker0")
            begin = time.monotonic()
            try:
                rc_at_gate = d.wait(timeout=3)
            except subprocess.TimeoutExpired:
                rc_at_gate = None
            assert not gate.exists() and p.poll() is None
            during = {"old_pid": old_pid, "peer_pid": peer_pid, "old_before": a["instance_id"],
                      "peer_before": b["instance_id"], "peer_alive": has_running_pid(peer_pid),
                      "old_alive": has_running_pid(old_pid), "update_pending": True,
                      "gate_present": False, "detach_exit": rc_at_gate,
                      "window_s": time.monotonic() - begin}
            assert during["old_alive"]
            lab.save(lab.root / "overlap.json", during)
        finally:
            gate.touch()
        p.wait(timeout=8)
        rc = d.wait(timeout=8)
        if rc == 0:
            detached = json.loads((lab.root / "peer-detach.json").read_bytes())
        else:
            retry_rc, detached = cli("detach", "worker0")
            assert retry_rc == 0, detached
        assert detached["ok"] and detached["data"]["was_running"]
        lab.names.discard("worker0")
        wait_for(lambda: not has_running_pid(peer_pid), "peer process exited", seconds=4)

    assert p.returncode == 0
    new, = route(target)
    new_pid = pid("worker")
    assert new["instance_id"] != a["instance_id"] and new_pid != old_pid and has_running_pid(new_pid)
    wait_for(lambda: not has_running_pid(old_pid), "old process reaped", seconds=4)
    after = prove_call(target, "Work", {"current": "after-update"}, {"new_result": "after-update"})
    assert not route(peer) and not has_running_pid(peer_pid)
    lab.save(lab.root / "post-update.json", {"new_pid": new_pid, "instance": new["instance_id"],
             "update_exit": p.returncode, "after_id": after, "old_exited": True, "peer_detached": True,
             "original_detach_exit": rc, "detach_receipt": detached})
    assert rc_at_gate == 0 and not during["peer_alive"], (
        "distinct peer did not detach while the first candidate was held", during, rc)
    return {"pair": "gated_update_and_distinct_detach", "after": after}

