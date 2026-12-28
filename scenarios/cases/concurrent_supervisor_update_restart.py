"""Ordinary SDK restart admitted while a same-domain rolling update is gated."""
import json
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.concurrent_supervisor_update_stop import wait_for
from scenarios.common import require

CASE = {
    "id": "concurrent_supervisor_update_restart", "title": "Same-domain update then restart preserve the saved candidate spec",
    "families": ["J07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/supervisor_restart_race_probe.py",
                "domains/python/rolling_restart_probe.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/concurrent_supervisor_update_stop.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    root = lab.root
    def routes(target):
        rc, value = lab.ctl("handlers", "--target", target, "--json")
        assert rc == 0, value
        return value["data"]["handlers"]

    def attach(role, filename, args, route):
        path = root / (role + ".json")
        definition = {"domain_id": role, "command": sys.executable, "working_dir": str(root),
                      "args": [str(Path(__file__).resolve().parents[2] / "domains/python" / filename), *args],
                      "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
        lab.save(path, definition)
        assert lab.ctl("attach", "--spec", str(path))[0] == 0
        lab.names.add(role)
        wait_for(lambda: routes(route), role + " active")
        return definition

    def launch(stack, role, data):
        path = root / (role + "-call.json")
        out = stack.enter_context(path.open("wb"))
        err = stack.enter_context(path.with_suffix(".stderr").open("wb"))
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args(role + ".go", "Go", data)],
                             cwd=root, env=lab.env, stdout=out, stderr=err,
                             **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}))
        def cleanup():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
        stack.callback(cleanup)
        return p, path

    def completed(call):
        p, path = call
        return require((p.wait(timeout=15), json.loads(path.read_text(encoding="utf8"))), "completed")["data"]

    initial_spec = attach("worker", "rolling_restart_probe.py", ["old", str(root)], "worker.work")
    original_route = routes("worker.work")[0]
    for role in ("updater", "restarter"):
        attach(role, "supervisor_restart_race_probe.py", [role], role + ".go")

    def worker_call(key, label):
        return require(lab.call("worker.work", "Work", {key: label}), "completed")
    before = worker_call("legacy", "before")
    candidate = dict(initial_spec)
    candidate["args"] = [initial_spec["args"][0], "new", str(root)]
    with ExitStack() as stack:
        update = launch(stack, "updater", {"spec": candidate})
        wait_for((root / "candidate-at-start").exists, "candidate before Ready")
        restart = launch(stack, "restarter", {})
        wait_for((root / "restarter-accepted.json").exists, "restart accepted before release")
        assert update[0].poll() is None and restart[0].poll() is None
        assert routes("worker.work")[0]["instance_id"] == original_route["instance_id"]
        during = worker_call("legacy", "during")
        assert update[0].poll() is None and restart[0].poll() is None
        assert not (root / "candidate-ready").exists()
        (root / "candidate-ready").touch(exist_ok=False)
        first = completed(update)
        second = completed(restart)
        u,r = first["result"], second["result"]
        assert u["domain_id"] == r["domain_id"] == "worker" and u["status"] == "updated" and r["status"] == "restarted"
        assert len({u["old_pid"], u["new_pid"], r["pid"]}) == 3
        def active():
            hs = routes("worker.work")
            return hs[0] if hs and hs[0]["instance_id"] > u["instance_id"] else None
        final_route = wait_for(active, "restarted saved candidate active", seconds=12)
        assert not has_running_pid(u["old_pid"]) and not has_running_pid(u["new_pid"]) and has_running_pid(r["pid"])
        final = worker_call("current", "after")
        assert final["data"] == {"new_result": "after"}
        starts = [json.loads(l) for l in (root / "new-starts.jsonl").read_text(encoding="utf8").splitlines()]
        assert starts == [{"pid": u["new_pid"]}, {"pid": r["pid"]}]
        for gen, receipts, pid, labels in (("old", [before,during], u["old_pid"], ["before","during"]),
                                         ("new", [final], r["pid"], ["after"])):
            desired = [{"id": q["message_id"], "generation": gen, "input": l, "pid": pid} for q,l in zip(receipts,labels)]
            for stage in ("entered","effect"):
                assert [json.loads(l) for l in (root / f"{gen}-{stage}.jsonl").read_text(encoding="utf8").splitlines()] == desired
    proof = {"original_instance": original_route["instance_id"], "update": first, "restart": second,
             "final_instance": final_route["instance_id"], "calls": [before,during,final], "gated_restart": True, "starts": starts}
    lab.save(root / "restart-order.json", proof)
    return {"generation_instances": [proof["original_instance"],u["instance_id"],proof["final_instance"]],
            "three_distinct_pids": True, "held_before_release": True, "actual_effects": 3}
