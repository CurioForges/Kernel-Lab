"""Known terminal results stay retrievable after independent audit and an unrelated call."""
import json
from pathlib import Path
import subprocess
import sys

from oracles.ledger import jsonl
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "python_retains_unconsumed_results",
    "title": "Python retains unconsumed terminal results until the owner reads them",
    "families": ["E06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/retained_result_probe.py",
                "domains/python/result_slot_probe.py", "oracles/ledger.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    fixtures = Path(__file__).resolve().parents[2] / "domains/python"
    for role, fixture, route, args in (
        ("target", "result_slot_probe.py", "work", ["target"]),
        ("source", "retained_result_probe.py", "run", []),
    ):
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixtures / fixture), *args],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(path))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + route, "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")
    labels = [f"held-{i}" for i in range(6)]
    for label in [*labels, "control"]:
        (lab.root / (label + "-release")).touch(exist_ok=False)
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    with (lab.root / "retention-caller.json").open("wb") as out, (lab.root / "retention-caller.err").open("wb") as err:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.run", "RunRetention", {})],
                                  cwd=lab.root, env=lab.env, stdout=out, stderr=err, creationflags=flags)
        try:
            p = lab.root / "retained.json"
            def checkpoint():
                assert caller.poll() is None, "source caller finished before read gate"
                return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

            before = wait_for(checkpoint, "terminal receipts held without consumer")
            ids = before["ids"]
            assert list(ids) == labels and len(set(ids.values())) == 6, before
            assert before["retained"] == before["before"] + 6, before
            expected = {}
            for i, label in enumerate(labels):
                mid = ids[label]
                status = "execution_failed" if i % 2 else "completed"
                payload = {"label": label, "accept": not bool(i % 2)}
                expected[label] = [mid, status, payload]
                assert before["terminal_receipts"][mid] == [status], before
                durable = state(lab.db, mid)
                assert not durable["live"] and not durable["outbox"], durable
                assert [(s, json.loads(d)) for s, d in durable["audit"]] == [(status, payload)], durable
            entered = jsonl(lab.root / "result-target-executions.jsonl")
            assert entered == [{"label": label, "id": ids[label]} for label in labels], entered
            control = require(lab.call("target.work", "Work", {"case": "control", "fail": False}), "completed")
            assert control["data"] == {"label": "control", "accept": True}
            assert caller.poll() is None
            (lab.root / "read-results").touch(exist_ok=False)
            caller.wait(timeout=8)
        finally:
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)
    reply = json.loads((lab.root / "retention-caller.json").read_text(encoding="utf-8"))
    result = require((caller.returncode, reply), "completed")["data"]
    assert result["held_before_read"] == before["retained"] and result["after_read"] == before["before"], result
    assert result["results"] == expected, result
    assert jsonl(lab.root / "result-target-executions.jsonl") == [
        *entered, {"label": "control", "id": control["message_id"]}]
    return {"retained_successes": 3, "retained_business_failures": 3, "read_in_reverse": True,
            "authoritative_audit_before_read": True, "independent_call_before_read": True, "no_reexecution": True}
