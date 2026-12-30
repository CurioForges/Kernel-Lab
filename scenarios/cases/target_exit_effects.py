"""Target exits at three observed business-effect boundaries, without a reply."""
import json
import subprocess
import sys
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from oracles.target_exit import check_target_exit
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require

CASE = {
    "id": "target_exit_effects", "title": "Target exits before, during and after synthetic effect",
    "families": ["D05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/exit_effect_probe.py", "oracles/ledger.py",
                "oracles/target_exit.py", "scenarios/cases/source_disconnect.py",
                "scenarios/recovery_fixture.py", "scenarios/common.py"],
}
VARIANTS = {
    "before_effect": b"",
    "during_effect": b"part-one\n",
    "after_effect_before_reply": b"part-one\npart-two\n",
}


def attach(lab, role, phase, mode):
    spec = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(Path(__file__).resolve().parents[2] / "domains/python/exit_effect_probe.py"), role, mode, phase, str(lab.root)],
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    path = lab.root / (role + "-" + mode + ".json")
    lab.save(path, spec)
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"could not start isolated effect fixture: {reply}")
    lab.names.add(role)
    eventually(lambda: route_count(lab, role + ".apply") == 1, "effect fixture registered")


def run_variant(lab, role, phase, expected):
    route = role + ".apply"
    attach(lab, role, phase, "original")
    entered = lab.root / (role + "-entered.jsonl")
    effect = lab.root / (role + "-effect.log")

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
        assert caller.poll() is None and not audit(), "request already terminal before exit"
        lab.save(lab.root / (role + "-before-exit.json"), {"phase": phase, "message_id": mid,
                 "state": "started", "outbox": pending(), "effect_hex": read_effect().hex()})
        (lab.root / (role + "-exit-gate")).touch(exist_ok=False)
        out, _ = caller.communicate(timeout=15)
        reply = json.loads(out)
        assert caller.returncode != 0, reply
        eventually(lambda: route_count(lab, route) == 0, "original target gone")
        terminal = audit()
        check_target_exit(mid, reply, terminal, jsonl(entered), live(), pending())
        assert read_effect() == expected, "effect changed after target exit"
    finally:
        if caller.poll() is None:
            caller.kill()
            caller.communicate(timeout=5)

    if lab.ctl("detach", role)[0] != 0:
        raise RuntimeError("could not remove isolated original spec")
    lab.names.discard(role)
    attach(lab, role, phase, "fresh")
    fresh = require(lab.call(route, "Apply", {}), "completed")
    assert fresh["message_id"] != mid, fresh
    assert jsonl(entered) == [first, {"message_id": fresh["message_id"], "generation": "fresh"}]
    assert read_effect() == expected and audit() == terminal and not live() and pending() == 0
    return {"phase": phase, "message_id": mid, "old_effect_hex": expected.hex(),
            "execution_outcome": "unknown", "old_entries": 1, "new_entries": 1}


def run(lab):
    result = [run_variant(lab, "effect" + str(i), phase, expected)
              for i, (phase, expected) in enumerate(VARIANTS.items())]
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0, ledger
    return {"variants": result, "termination": "target self-exit before reply"}
