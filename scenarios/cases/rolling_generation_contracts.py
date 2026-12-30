"""Exercise request and response schemas across a real rolling cutover."""
import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from oracles.ledger import jsonl, snapshot
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "rolling_generation_contracts", "title": "Old in-flight result and new calls use their own generation schemas",
    "families": ["A05", "B08", "B10", "J03", "K10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_contract_probe.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "oracles/ledger.py", "domains/python/discovery_client.py"],
}


def wait_for(probe, label, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = probe()
        if value:
            return value
        time.sleep(.01)
    raise RuntimeError("fixture deadline: " + label)


def spec(lab, generation):
    path = lab.root / (generation + ".json")
    lab.save(path, {"domain_id": "worker", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/rolling_contract_probe.py"),
                             generation, str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    return str(path)


def run(lab):
    def rows(gen, stage):
        return jsonl(lab.root / f"{gen}-{stage}.jsonl")

    def call(data):
        return lab.cli(*lab.call_args("worker.work", "Work", data), timeout=5)

    def complete(result, expected):
        rc, receipt = result
        assert rc == 0 and receipt["status"] == "completed" and receipt["data"] == expected, result
        mid = receipt["message_id"]
        durable = state(lab.db, mid)
        assert not durable["live"] and not durable["outbox"], durable
        assert [(row[0], json.loads(row[1])) for row in durable["audit"]] == [("completed", expected)], durable
        return mid

    def spawn(stack, label, *args):
        out_path = lab.root / (label + ".json")
        out = stack.enter_context(out_path.open("wb"))
        err = stack.enter_context((lab.root / (label + ".stderr")).open("wb"))
        p = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env, stdout=out, stderr=err, **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}))

        def stop():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)

        stack.callback(stop)
        return p, out_path

    assert lab.ctl("attach", "--spec", spec(lab, "old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1].get("data", {}).get("count"),
             "old contract visible")
    file = lab.root / "rolling-discovery-client.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/discovery_client.py"
    lab.save(file, {"domain_id": "observer", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), "observer"], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(file))[0] == 0
    lab.names.add("observer")
    wait_for(lambda: lab.ctl("handlers", "--target", "observer.inspect", "--json")[1]
             .get("data", {}).get("count") == 1, "SDK discovery client ready")

    def visible_contract(generation):
        key = "legacy" if generation == "old" else "current"
        contract = None
        for inactive in (False, True):
            result = require(lab.call("observer.inspect", "Inspect",
                                       {"view": "full", "scope": "business", "target": "worker.work",
                                        "include_inactive": inactive}), "completed")["data"]
            assert result["status"] == "completed", result
            data = result["data"]
            assert data["count"] == 1 and data["routes"] == ["worker.work"], data
            row, = data["handlers"]
            message, = row["contract"]["messages"]
            assert row["status"] == "active" and row["target"] == "worker.work", row
            assert message["data_schema"]["required"] == [key], message
            assert message["result_schema"]["required"] == [generation + "_result"], message
            if contract is not None:
                assert row == contract, (row, contract)
            contract = row
        return contract["instance_id"]

    old_instance = visible_contract("old")
    with ExitStack() as stack:
        held, held_path = spawn(stack, "held-caller", *lab.call_args("worker.work", "Work", {"legacy": "held"}))
        entered = wait_for(lambda: rows("old", "entered"), "old handler entered")
        old_id = entered[0]["id"]
        wait_for(lambda: [r[0] for r in state(lab.db, old_id)["live"]] == ["started"], "old Started durable")
        update, update_path = spawn(stack, "update", "control", "update", "worker", "--spec",
                                    spec(lab, "new"), "--pipe", lab.pipe)
        wait_for((lab.root / "candidate-at-start").exists, "candidate on_start")
        assert visible_contract("old") == old_instance
        require(call({"current": "too-early"}), "contract_invalid")
        assert rows("new", "entered") == [] and rows("old", "effect") == [] and held.poll() is None
        during_id = complete(call({"legacy": "while-candidate"}), {"old_result": "while-candidate"})
        before_ready = [{"id": during_id, "generation": "old", "input": "while-candidate"}]
        for label in ("held-gate-second", "held-gate-third"):
            assert not (lab.root / "candidate-ready").exists()
            assert update.poll() is None and visible_contract("old") == old_instance
            mid = complete(call({"legacy": label}), {"old_result": label})
            before_ready.append({"id": mid, "generation": "old", "input": label})
        assert not rows("new", "entered") and rows("old", "effect") == before_ready
        lab.save(lab.root / "pre-ready-witness.json", before_ready)
        assert held.poll() is None and update.poll() is None

        # Cut over with the old business call held independently of the new request.
        (lab.root / "candidate-ready").touch(exist_ok=False)
        deadline = time.monotonic() + 5
        for attempt in range(100):
            result = call({"current": "new-positive"})
            if result[1].get("status") == "completed":
                break
            require(result, "contract_invalid")
            if time.monotonic() >= deadline:
                raise RuntimeError("fixture deadline: new contract did not become callable")
            time.sleep(.01)
        else:
            raise RuntimeError("fixture deadline: new contract did not become callable")
        new_id = complete(result, {"new_result": "new-positive"})
        assert held.poll() is None and rows("old", "effect") == before_ready
        assert [r[0] for r in state(lab.db, old_id)["live"]] == ["started"]
        new_instance = visible_contract("new")
        assert new_instance != old_instance
        (lab.root / "release-old").touch(exist_ok=False)
        rc = held.wait(timeout=5)
        assert complete((rc, json.loads(held_path.read_text(encoding="utf-8"))), {"old_result": "held"}) == old_id
        assert update.wait(timeout=5) == 0, update_path.read_text(encoding="utf-8")
        assert visible_contract("new") == new_instance
        require(call({"legacy": "too-late"}), "contract_invalid")
        initial = {"id": old_id, "generation": "old", "input": "held"}
        expected_old = [initial, *before_ready]
        expected_new = [{"id": new_id, "generation": "new", "input": "new-positive"}]
        assert len({old_id, during_id, new_id}) == 3
        assert rows("old", "entered") == expected_old and rows("old", "effect") == [*before_ready, initial]
        assert rows("new", "entered") == rows("new", "effect") == expected_new
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
    assert ledger["live"] == ledger["outbox"] == 0, ledger
    return {"old_started_before_update": old_id, "old_success_while_candidate_waited": during_id,
            "new_call_completed_while_old_held": new_id, "candidate_rejected_before_ready": True,
            "public_full_discovery": {"candidate": "old_active_only", "draining": "new_active_only",
                                      "active": "new_active_only", "include_inactive": "same_projection"},
            "old_schema_rejected_after_update": True, "effects": 5, "pre_ready_calls": len(before_ready), "ledger": ledger}
