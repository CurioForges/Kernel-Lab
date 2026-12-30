"""Correlate sequential registration boundaries with the actual executing generation."""
import json
import sys
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require
from scenarios.cases.file_boot_effective_specs import running
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "registration_generation_witness",
    "title": "Sequential registration boundaries preserve actual target generation identity",
    "families": ["C08"],
    "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/file_boot_spec_probe.py",
                "scenarios/cases/file_boot_effective_specs.py",
                "scenarios/cases/rolling_generation_contracts.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    name, target = "bound", "bound.inspect"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/file_boot_spec_probe.py"
    expected, phases, identities = [], [], []

    def view():
        rc, r = lab.ctl("handlers", "--target", target, "--view", "full", "--json")
        assert rc == 0 and r["ok"], r
        return r["data"]

    def observed_domain():
        rc, r = lab.ctl("snapshot")
        assert rc == 0 and r["ok"], r
        return [x for x in r["data"]["domains"] if x["domain_id"] == name]

    def absent(phase):
        directory = view()
        assert directory["count"] == 0 and directory["routes"] == directory["handlers"] == []
        assert observed_domain() == []
        reply = require(lab.call(target, "Inspect", {"tag": phase}), "target_invalid")
        assert reply["data"]["error"] == "target_not_found_or_inactive"
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?",
                     (reply["message_id"],)) == [(target, "target_invalid")]
        phases.append({"phase": phase, "reply": reply, "directory": directory})

    absent("before-register")
    for generation in ("first", "second"):
        spec = lab.root / (generation + ".json")
        lab.save(spec, {"domain_id": name, "command": sys.executable,
                        "working_dir": str(lab.root),
                        "args": [str(fixture), name, str(lab.root), generation],
                        "env": {"PYTHONPATH": str(lab.sdk), "LAB_BOOT_MARKER": generation},
                        "auto_restart": False})
        rc, attached = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0 and attached["ok"], attached
        lab.names.add(name)
        pid = attached["data"]["pid"]
        directory = wait_for(lambda: (d if (d := view())["count"] == 1 else None),
                             "real registration visible")
        item, = directory["handlers"]
        assert item["target"] == target and item["status"] == "active"
        instance = item["instance_id"]
        assert instance and running(pid)
        row, = observed_domain()
        assert row["pid"] == pid and target in row["routes"]
        startup = json.loads((lab.root / (name + "-startup.json")).read_bytes())
        assert startup["pid"] == pid and startup["env"] == generation
        identities.append({"generation": generation, "instance_id": instance, "pid": pid,
                           "startup": startup, "contract": item["contract"]})
        for boundary in ("after-register", "before-unregister"):
            tag = generation + "-" + boundary
            reply = require(lab.call(target, "Inspect", {"tag": tag}), "completed")
            mid = reply["message_id"]
            body = {"name": name, "pid": pid, "tag": tag, "message_id": mid}
            # The target queries the public runtime from inside this actual handler.
            assert reply["data"] == {**body, "routes": [
                {"domain_id": name, "instance_id": instance, "status": "Active"}]}
            assert view() == directory
            current, = observed_domain()
            assert current["pid"] == pid and running(pid)
            assert [(t,s,json.loads(d)) for t,s,d in query(
                lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (mid,)
            )] == [(target, "completed", reply["data"])]
            expected.append(body)
            phases.append({"phase": tag, "reply": reply, "directory": directory,
                           "observed_pid": current["pid"]})
        rc, detached = lab.ctl("detach", name)
        assert rc == 0 and detached["ok"], detached
        lab.names.remove(name)
        wait_for(lambda: not running(pid), "actual prior worker exit")
        absent(generation + "-after-unregister")
    assert identities[0]["instance_id"] != identities[1]["instance_id"]
    assert identities[0]["pid"] != identities[1]["pid"]
    assert jsonl(lab.root / (name + "-executions.jsonl")) == expected
    assert len({p["reply"]["message_id"] for p in phases}) == len(phases)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0
    assert not ledger["duplicate_terminal"]
    lab.save(lab.root / "generation-boundaries.json", {"identities": identities, "phases": phases,
             "effects": expected, "ledger": ledger})
    return {"completed": len(expected), "refused": len(phases) - len(expected),
            "distinct_generations": len(identities), "sequential_only": True,
            "target_runtime_identity": True}
