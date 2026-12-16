"""The old generation's retirement must not clear its replacement's progress."""
import subprocess
import sys
from pathlib import Path
from contextlib import ExitStack

from oracles.ledger import query
from scenarios.cases.progress_state_isolation import attach, wait_for
from scenarios.common import require

CASE = {
    "id": "rolling_progress_cleanup", "title": "Rolling retirement clears only the old generation's active progress",
    "families": ["H06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_progress_probe.py",
                "domains/python/progress_state_probe.py", "scenarios/cases/progress_state_isolation.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    attach(lab, "listener", "snapshot")
    wait_for((lab.root / "progress-subscribed").exists, "listener subscribed")
    attach(lab, "beta", "emit")
    require(lab.call("beta.emit", "Emit", {"label": "roll-control", "frac": .5}), "completed")

    def spec(gen):
        path = lab.root / (gen + "-rolling.json")
        script = Path(__file__).resolve().parents[2] / "domains/python/rolling_progress_probe.py"
        lab.save(path, {"domain_id": "worker", "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), gen], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        return str(path)

    def active():
        data = require(lab.call("listener.snapshot", "Snapshot", {}), "completed")["data"]
        relevant = [r for r in data["progress"] if r["message"].startswith("lab-progress-roll-")]
        result = {(r["source_domain"], r["key"]): r for r in relevant}
        assert len(result) == len(relevant)
        return result

    prior = ("worker", "roll-old")
    new = ("worker", "roll-new")
    control = ("beta", "shared")
    assert lab.ctl("attach", "--spec", spec("old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.old", "--json")[1]
             .get("data", {}).get("count"), "old route")
    with ExitStack() as stack:
        def spawn(label, *args):
            output = stack.enter_context((lab.root / (label + ".json")).open("wb"))
            error = stack.enter_context((lab.root / (label + ".stderr")).open("wb"))
            proc = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                                    stdout=output, stderr=error)
            def reap():
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
            stack.callback(reap)
            return proc

        old = spawn("old-caller", *lab.call_args("worker.old", "Emit", {}))
        before = wait_for(lambda: (rows if set(rows := active()) == {prior, control} else None), "old active")
        update = spawn("rolling-control", "control", "update", "worker", "--spec", spec("new"), "--pipe", lab.pipe)
        wait_for(lambda: lab.ctl("handlers", "--target", "worker.new", "--json")[1]
                 .get("data", {}).get("count"), "new route")
        assert require(lab.call("worker.new", "Emit", {}), "completed")["data"] == {"generation": "new"}
        overlap = wait_for(lambda: (rows if new in (rows := active()) else None), "new active")
        assert old.poll() is None and update.poll() is None, "old not held during cutover"
        assert set(overlap) == {prior, new, control}, overlap
        (lab.root / "release-retiring").touch(exist_ok=False)
        assert old.wait(timeout=6) == 0 and update.wait(timeout=6) == 0
        after = wait_for(lambda: (rows if prior not in (rows := active()) else None), "retired progress cleared")
        assert set(after) == {new, control} and after[new] == overlap[new] and after[control] == before[control]
    assert not query(lab.db, "SELECT message FROM hub_logs WHERE message LIKE 'lab-progress-roll-%'")
    return {"old_new_overlap_witnessed": True, "old_entry_removed": True,
            "new_and_other_domain_entries_preserved": True, "distinct_progress_keys": True}
