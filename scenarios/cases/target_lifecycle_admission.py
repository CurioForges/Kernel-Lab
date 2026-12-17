"""Unknown, registering, active and detached routes resolve against live membership."""
import json

from oracles.ledger import jsonl, snapshot
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "target_lifecycle_admission", "title": "Unready and detached routes reject until their generation is active",
    "families": ["C08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_contract_probe.py", "oracles/ledger.py",
                "domains/python/pre_registration_probe.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py"],
}


def run(lab):
    seen = {}

    def status(target, label, request, expected_status, expected_result=None):
        result = require(lab.cli(*lab.call_args(target, "Work", request), timeout=6), expected_status)
        if expected_result is not None:
            assert result["data"] == expected_result, result
        else:
            assert result["data"].get("error") == "target_not_found_or_inactive", result
        mid = result["message_id"]
        row = state(lab.db, mid)
        assert not row["live"] and not row["outbox"], row
        assert [(r[0], json.loads(r[1])) for r in row["audit"]] == [(expected_status, result["data"])], row
        seen[label] = mid
        return mid

    def count():
        rc, reply = lab.ctl("handlers", "--target", "worker.work", "--json")
        if rc:
            raise RuntimeError("handler query failed")
        return reply["data"]["count"]

    target = "worker.work"
    assert count() == 0
    status(target, "absent", {"current": "not-run"}, "target_invalid")

    launch = spec(lab, "new")
    config = json.loads((lab.root / "new.json").read_text(encoding="utf-8"))
    config["args"][0] = config["args"][0].replace("rolling_contract_probe.py", "pre_registration_probe.py")
    lab.save(lab.root / "new.json", config)
    rc, reply = lab.ctl("attach", "--spec", launch)
    if rc:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add("worker")
    wait_for((lab.root / "pre-registration").exists, "child started but has not registered")
    assert count() == 0
    status(target, "not-ready", {"current": "not-run"}, "target_invalid")
    assert not (lab.root / "new-entered.jsonl").exists()

    (lab.root / "candidate-ready").touch(exist_ok=False)
    (lab.root / "allow-registration").touch(exist_ok=False)
    wait_for(count, "first generation Active")
    first = status(target, "active", {"current": "first"}, "completed", {"new_result": "first"})
    status("worker.missing", "missing-handler", {"current": "not-run"}, "target_invalid")

    assert lab.ctl("detach", "worker")[0] == 0
    lab.names.remove("worker")
    assert count() == 0
    status(target, "detached", {"current": "not-run"}, "target_invalid")

    rc, reply = lab.ctl("attach", "--spec", spec(lab, "old"))
    if rc:
        raise RuntimeError(f"fixture reattach failed: {reply}")
    lab.names.add("worker")
    wait_for(count, "same domain ID Active again")
    again = status(target, "reused-id", {"legacy": "again"}, "completed", {"old_result": "again"})
    assert len(set(seen.values())) == len(seen), seen
    for generation, mid, payload in (("new", first, "first"), ("old", again, "again")):
        expected = [{"id": mid, "generation": generation, "input": payload}]
        assert jsonl(lab.root / f"{generation}-entered.jsonl") == expected
        assert jsonl(lab.root / f"{generation}-effect.jsonl") == expected
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
    assert ledger["live"] == ledger["outbox"] == 0, ledger
    return {"durable_identifiers": seen, "executed": 2, "rejected_before_delivery": 4, "ledger": ledger}
