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


def run(lab, *, same_key=False):
    attach(lab, "listener", "snapshot")
    wait_for((lab.root / "progress-subscribed").exists, "listener subscribed")
    attach(lab, "beta", "emit")
    require(lab.call("beta.emit", "Emit", {"label": "roll-control", "frac": .5}), "completed")

    def spec(gen):
        path = lab.root / (gen + "-rolling.json")
        script = Path(__file__).resolve().parents[2] / "domains/python/rolling_progress_probe.py"
        lab.save(path, {"domain_id": "worker", "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), gen] + (["same-key"] if same_key else []), "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        return str(path)

    def active():
        data = require(lab.call("listener.snapshot", "Snapshot", {}), "completed")["data"]
        relevant = [r for r in data["progress"] if r["message"].startswith("lab-progress-roll-")]
        result = {(r["source_domain"], r["message"]): r for r in relevant}
        assert len(result) == len(relevant)
        return result

    prior = ("worker", "lab-progress-roll-old")
    new = ("worker", "lab-progress-roll-new")
    control = ("beta", "lab-progress-roll-control")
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

        assert require(lab.call("worker.old", "Emit", {}), "completed")["data"] == {"generation": "old"}
        before = wait_for(lambda: (rows if set(rows := active()) == {prior, control} else None), "old active")
        update = spawn("rolling-control", "control", "update", "worker", "--spec", spec("new"), "--pipe", lab.pipe)
        overlap = wait_for(lambda: (rows if new in (rows := active()) else None), "replacement startup progress")
        assert update.poll() is None
        assert not (lab.root / "activate-candidate").exists()
        assert overlap[control] == before[control]
        if same_key:
            assert before[prior]["key"] == overlap[new]["key"] == "roll-shared"
        else:
            assert set(overlap) == {prior, new, control}, overlap
            assert overlap[prior] == before[prior]
            assert (overlap[prior]["key"], overlap[new]["key"], overlap[control]["key"]) == (
                "roll-old", "roll-new", "shared")

        (lab.root / "activate-candidate").touch(exist_ok=False)
        assert update.wait(timeout=6) == 0
        after = wait_for(lambda: (rows if prior not in (rows := active()) else None), "retired progress cleared")
        if not same_key:
            assert set(after) == {new, control} and after[new] == overlap[new] and after[control] == before[control]
    if same_key:
        new_call = require(lab.call("worker.new", "Emit", {}), "completed")
        assert new_call["data"] == {"generation": "new"}
        lab.save(lab.root / "same-key-overlap.json", {
            "before": list(before.values()), "overlap": list(overlap.values()),
            "after": list(after.values()), "new_call": new_call["message_id"],
        })
    assert not query(lab.db, "SELECT message FROM hub_logs WHERE message LIKE 'lab-progress-roll-%'")
    if same_key:
        assert set(overlap) == {prior, new, control}, (
            "candidate progress replaced old generation before activation",
            list(overlap), list(after))
        assert overlap[prior] == before[prior]
        assert set(after) == {new, control} and after[new] == overlap[new] and after[control] == before[control]
    return {"old_new_overlap_witnessed": True, "old_entry_removed": True,
            "new_and_other_domain_entries_preserved": True, "distinct_progress_keys": not same_key}
