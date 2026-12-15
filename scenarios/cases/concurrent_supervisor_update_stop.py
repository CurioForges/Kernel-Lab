"""A gated update holds its own domain, not unrelated supervisor operations."""
import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import spec
from scenarios.common import require

CASE = {
    "id": "concurrent_supervisor_update_stop", "title": "Same-domain update/stop serialize while an unrelated stop proceeds",
    "families": ["J07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/supervisor_race_probe.py",
                "domains/python/rolling_contract_probe.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def wait_for(check, label, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(.025)
    raise RuntimeError("required concurrency checkpoint missing: " + label)


def run(lab):
    def visible(target):
        rc, value = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0, value
        return value["data"]["count"] == 1

    def attach(role, route, path=None):
        if path is None:
            path = lab.root / f"{role}.json"
            script = Path(__file__).resolve().parents[2] / "domains/python/supervisor_race_probe.py"
            lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                            "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc != 0:
            raise RuntimeError(f"fixture attach failed: {reply}")
        lab.names.add(role)
        wait_for(lambda: visible(f"{role}.{route}"), role + " active")

    def launch(stack, role, data):
        path = lab.root / f"{role}-call.json"
        out = stack.enter_context(path.open("wb"))
        error = stack.enter_context(path.with_suffix(".stderr").open("wb"))
        cmd = [str(lab.args.kernel), *lab.call_args(role + ".go", "Go", data)]
        p = subprocess.Popen(cmd, cwd=lab.root, env=lab.env, stdout=out, stderr=error)

        def cleanup():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)

        stack.callback(cleanup)
        return p, path

    def outcome(call):
        proc, path = call
        rc = proc.wait(timeout=8)
        data = json.loads(path.read_text(encoding="utf-8"))
        return require((rc, data), "completed")["data"]["result"]

    lab.attach("worker0")
    attach("worker", "work", spec(lab, "old"))
    for role in ("updater", "stopper", "other"):
        attach(role, "go")
    assert require(lab.call("worker.work", "Work", {"legacy": "before"}), "completed")["data"] == {"old_result": "before"}
    candidate = Path(spec(lab, "new"))
    with ExitStack() as stack:
        update = launch(stack, "updater", {"spec": json.loads(candidate.read_text(encoding="utf-8"))})
        wait_for((lab.root / "candidate-at-start").exists, "candidate gated before cutover")
        stop = launch(stack, "stopper", {})
        wait_for((lab.root / "stopper-accepted.json").exists, "second SDK sender obtained stop request ID")
        # Third domain's stop completes while the first two are in flight, guarding
        # against merely serializing all lifecycle commands on a global lock.
        other = launch(stack, "other", {})
        other_result = outcome(other)
        assert other_result["domain_id"] == "worker0" and other_result["was_running"] is True
        assert update[0].poll() is None and stop[0].poll() is None
        assert visible("worker.work") and not visible("worker0.echo")
        assert require(lab.call("worker.work", "Work", {"legacy": "during"}), "completed")["data"] == {
            "old_result": "during"}
        (lab.root / "candidate-ready").touch(exist_ok=False)
        new = outcome(update)
        stopped = outcome(stop)
        assert new["domain_id"] == "worker" and new["old_pid"] != new["new_pid"], new
        assert stopped["domain_id"] == "worker" and stopped["was_running"] is True, stopped
        assert not visible("worker.work")
        assert not has_running_pid(new["old_pid"]) and not has_running_pid(new["new_pid"])
    require(lab.call("worker.work", "Work", {"current": "after-stop"},), "target_invalid")
    return {"update_then_stop_same_domain": True, "unrelated_stop_completed_during_gate": True,
            "stop_request_accepted_before_release": True, "old_and_new_processes_exited": True}
