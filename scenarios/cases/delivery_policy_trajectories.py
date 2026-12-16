"""Verify SDK send/wait, published lifecycle and independent storage by delivery policy."""
import json
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, snapshot
from scenarios.recovery_fixture import state

CASE = {
    "id": "delivery_policy_trajectories", "title": "SDK delivery stages, execution and persistence by policy",
    "families": ["C01", "L01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/delivery_policy_probe.py", "oracles/ledger.py",
                "scenarios/recovery_fixture.py"],
}
POLICIES = ("Durable", "Volatile", "Ephemeral")


def wait_for(probe, label, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = probe()
        if result:
            return result
        time.sleep(.02)
    raise RuntimeError("test checkpoint not reached: " + label)


def attach(lab, role, handler):
    path = lab.root / f"{role}.json"
    lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/delivery_policy_probe.py"),
                             role, str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"attach failed for {role}: {reply}")
    lab.names.add(role)
    wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")[1]
             .get("data", {}).get("count"), f"{role}.{handler} active")


def run(lab):
    attach(lab, "target", "work")
    attach(lab, "source", "drive")
    expected_execution = []
    distinct_ids = set()
    checks = {}

    def records(name):
        return jsonl(lab.root / (name + ".jsonl"))

    for kind in POLICIES:
        for outcome, terminal in (("success", "completed"), ("failure", "execution_failed"),
                                  ("absent", "target_invalid")):
            label = f"{kind}-{outcome}"
            gate = lab.root / ("release-" + label)
            data = {"id": label, "kind": kind, "outcome": outcome}
            path = lab.root / (label + ".json")
            with path.open("wb") as out, path.with_suffix(".stderr").open("wb") as err:
                p = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.drive", "Drive", data)],
                                     cwd=lab.root, env=lab.env, stdout=out, stderr=err)
                try:
                    mid = wait_for(lambda: next((r["id"] for r in records("submitted") if r["case"] == label),
                                                None), label + " sent ID")
                    assert mid not in distinct_ids
                    distinct_ids.add(mid)
                    if outcome != "absent":
                        row = {"case": label, "id": mid, "kind": kind}
                        wait_for(lambda: row in records("entries"), label + " target entry")
                        wait_for(lambda: any(r["message_id"] == mid and r["status"] == "started"
                                             for r in records("observed")), label + " source saw Started")
                        live = state(lab.db, mid)
                        if kind == "Durable":
                            assert [r[0] for r in live["live"]] == ["started"] and len(live["outbox"]) == 1, live
                        else:
                            assert not live["live"] and not live["outbox"], live
                        assert not live["audit"] and row not in records("effects") and p.poll() is None
                        expected_execution.append(row)
                        gate.touch(exist_ok=False)
                    rc = p.wait(timeout=12)
                finally:
                    if p.poll() is None:
                        p.kill()
                        p.wait(timeout=5)
            outer = json.loads(path.read_text(encoding="utf-8"))
            assert rc == 0 and outer["status"] == "completed", outer
            sent = outer["data"]
            result = sent["result"]
            assert sent["sent_id"] == result["message_id"] == mid and result["status"] == terminal, sent
            seen = [r for r in records("observed") if r["message_id"] == mid]
            stages = [r["status"] for r in seen]
            assert stages == (["sent", "received", "started", terminal] if outcome != "absent"
                              else [terminal]), seen
            for field in ("target", "seq", "logical_id"):
                values = {r[field] for r in seen}
                assert len(values) == 1 and None not in values, seen
            expected_target = "missing.work" if outcome == "absent" else "target.work"
            assert all(r["target"] == expected_target for r in seen), seen
            assert seen[-1]["data"] == result["data"], (seen, result)
            if outcome == "success":
                assert result["data"] == {"marker": label}
            elif outcome == "failure":
                assert result["data"] == {"marker": label, "why": "synthetic rejection"}
            stored = state(lab.db, mid)
            assert not stored["live"] and not stored["outbox"], stored
            if kind == "Durable":
                assert [r[0] for r in stored["audit"]] == [terminal], stored
                assert json.loads(stored["audit"][0][1]) == result["data"], stored
            else:
                assert not stored["audit"], stored
            checks[label] = {
                "stages": stages, "message_id": mid, "logical_id": seen[-1]["logical_id"],
                "target": expected_target, "result": result["data"],
                "executed": outcome != "absent", "audit": bool(stored["audit"]),
            }
            lab.save(lab.root / "delivery-policy-checks.json", checks)
    assert records("entries") == records("effects") == expected_execution
    observed = records("observed")
    assert {row["message_id"] for row in observed} == distinct_ids, observed
    assert len(observed) == 27, observed
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
    assert ledger["live"] == ledger["outbox"] == 0, ledger
    return {"requests": checks, "independent_effect_count": len(expected_execution), "ledger": ledger}
