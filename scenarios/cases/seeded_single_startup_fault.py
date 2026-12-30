"""A deterministic mixed schedule with one observable synthetic startup fault."""
import json
from pathlib import Path
import random
import sys

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "seeded_single_startup_fault",
    "title": "One rejected candidate in a seeded call and storage schedule",
    "families": ["M06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/candidate_startup_probe.py",
                "oracles/ledger.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    seed = 52183
    rng = random.Random(seed)
    before = ["write", "call", "call", "write"]
    after = ["read", "write", "call", "read"]
    rng.shuffle(before)
    rng.shuffle(after)
    schedule = [*before, "candidate_start_error", *after]
    lab.save(lab.root / "seeded-plan.json", {"seed": seed, "schedule": schedule, "domain": "worker0",
                                            "candidate": "candidate_startup_probe.py/start-error"})
    lab.attach("worker0")

    def owner():
        rc, routes = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and routes["data"]["count"] == 1, routes
        rc, domains = lab.ctl("list")
        assert rc == 0, domains
        [domain] = domains["data"]["domains"]
        assert domain["domain_id"] == "worker0"
        return routes["data"]["handlers"][0]["instance_id"], domain["pid"]

    initial = owner()
    seen, expected, records = [], [], set()
    for step, op in enumerate(schedule):
        if op == "candidate_start_error":
            script = Path(__file__).resolve().parents[2] / "domains/python/candidate_startup_probe.py"
            config = lab.root / "single-error.json"
            lab.save(config, {"domain_id": "worker0", "command": sys.executable,
                              "working_dir": str(lab.root),
                              "args": [str(script), "start-error", str(lab.root)],
                              "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
            rc, failed = lab.ctl("update", "worker0", "--spec", str(config), "--timeout-ms", "5500")
            assert rc != 0 and failed["error"] == "update_failed", failed
            assert (lab.root / "entered-start-error").is_file(), "candidate did not hit the selected fault"
            pid = int((lab.root / "candidate-start-error.pid").read_text())
            assert pid != initial[1]
            wait_for(lambda: not has_running_pid(pid), "only failed candidate exited")
            assert owner() == initial and has_running_pid(initial[1])
            seen.append(pid)
        elif op == "read":
            payload = require(lab.call("worker0.read", "Read", {}), "completed")["data"]
            assert sorted((row["record_id"], row["data"]) for row in payload["items"]) == [
                (key, {"id": key}) for key in sorted(records)]
        else:
            mode, key = "store" if op == "write" else "echo", f"seed-{seed}-{step}"
            answer = require(lab.echo(key, mode), "completed")
            value = {"id": key, "role": "worker0", "generation": "old"}
            assert answer["data"] == value, answer
            mid = answer["message_id"]
            audit = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
            assert [(status, json.loads(data)) for status, data in audit] == [("completed", value)], audit
            expected.append(dict(value, message_id=mid, mode=mode))
            if op == "write":
                records.add(key)
        assert owner() == initial
    assert len(seen) == 1 and not has_running_pid(seen[0])
    assert sorted(p.name for p in lab.root.glob("candidate-*.pid")) == ["candidate-start-error.pid"]
    assert sorted(p.name for p in lab.root.glob("entered-*")) == ["entered-start-error"]
    actual = jsonl(lab.root / "worker0-executions.jsonl")
    assert actual == expected and len({row["message_id"] for row in actual}) == len(expected)
    stored = query(lab.db, "SELECT record_id,data FROM store_worker0 WHERE category='proof'")
    assert sorted((key, json.loads(value)) for key, value in stored) == [
        (key, {"id": key}) for key in sorted(records)], stored
    end = snapshot(lab.db)
    assert not end["duplicate_terminal"] and end["live"] == end["outbox"] == 0
    assert end["integrity"] == [("ok",)]
    return {"seed": seed, "schedule": schedule, "fault_count": len(seen),
            "fault_cutpoint": "candidate_on_start", "original_owner_unchanged": True,
            "unique_echo_executions": len(expected), "persisted_records": len(records)}
