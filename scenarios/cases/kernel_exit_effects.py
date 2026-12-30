"""Kernel exits at the same independently observed effect boundaries as the target test."""
import json
import subprocess

from oracles.ledger import jsonl, query
from scenarios.cases.source_disconnect import eventually
from scenarios.cases.target_exit_effects import VARIANTS, attach
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "kernel_exit_effects", "title": "Kernel exits before, during and after synthetic effect",
    "families": ["D05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/exit_effect_probe.py", "oracles/ledger.py",
                "oracles/target_exit.py", "oracles/recovery.py", "oracles/transaction_fault.py",
                "scenarios/cases/source_disconnect.py", "scenarios/cases/target_exit_effects.py",
                "scenarios/terminal_delete_fixture.py", "scenarios/recovery_fixture.py", "scenarios/common.py"],
}


def run_variant(lab, role, phase, expected):
    route = role + ".apply"
    attach(lab, role, phase, "original")
    entered = lab.root / (role + "-entered.jsonl")
    effect = lab.root / (role + "-effect.log")
    gate = lab.root / (role + "-exit-gate")

    def read_effect():
        return effect.read_bytes() if effect.exists() else b""

    args = lab.call_args(route, "Apply", {})
    caller = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        first = eventually(lambda: next(iter(jsonl(entered)), None), "target entered")
        mid = first["message_id"]

        def live():
            return query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))

        def pending():
            return query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0]

        def audit():
            return query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))

        eventually(lambda: live() == [("started",)] and pending() == 1, "Started and outbox persisted")
        eventually(lambda: read_effect() == expected, "independent expected effect")
        assert caller.poll() is None and not audit() and not gate.exists()
        lab.save(lab.root / (role + "-before-kernel-exit.json"), {"phase": phase, "message_id": mid,
                 "state": "started", "outbox": pending(), "effect_hex": read_effect().hex()})
        termination = abort_owned_kernel(lab, "kernel exit at effect boundary " + phase)
        out, _ = caller.communicate(timeout=15)
        assert caller.returncode != 0, out
    finally:
        if caller.poll() is None:
            caller.kill()
            caller.communicate(timeout=5)

    lab.start()
    terminal = audit()
    assert len(terminal) == 1 and terminal[0][0] == "execution_failed", terminal
    outcome = json.loads(terminal[0][1])
    assert outcome["error"] == "kernel_restarted_with_inflight_delivery", terminal
    assert outcome["execution_outcome"] == "unknown", terminal
    assert not live() and pending() == 0
    attach(lab, role, phase, "fresh")
    fresh = require(lab.call(route, "Apply", {}), "completed")
    assert fresh["message_id"] != mid, fresh
    assert jsonl(entered) == [first, {"message_id": fresh["message_id"], "generation": "fresh"}]
    assert read_effect() == expected and audit() == terminal and not live() and pending() == 0
    assert not gate.exists()
    return {"phase": phase, "message_id": mid, "old_effect_hex": expected.hex(),
            "termination": termination, "execution_outcome": "unknown", "old_entries": 1, "new_entries": 1}


def run(lab):
    return {"variants": [run_variant(lab, "keffect" + str(i), phase, expected)
                         for i, (phase, expected) in enumerate(VARIANTS.items())]}
