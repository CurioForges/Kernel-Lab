"""A disconnected CLI waiter does not cancel already-started Durable work."""
import json
import subprocess

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "cli_business_waiter_disconnect", "title": "An accepted Durable CLI call survives client exit",
    "families": ["K09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py", "scenarios/common.py",
                "scenarios/cases/source_disconnect.py", "scenarios/recovery_fixture.py", "oracles/ledger.py"],
}


def run(lab):
    attach(lab, "target", "finish", "stable")
    entered = lab.root / "target-stable-entered.jsonl"
    effect = lab.root / "target-stable-effect.jsonl"
    release = lab.root / "release-worker"
    target = "target.finish"
    expected = {"effect": "done"}
    kernel = lab.p
    with (lab.root / "disconnected-cli.log").open("wb") as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args(target, "Finish", {})],
                                  cwd=lab.root, env=lab.env, stdout=out, stderr=out,
                                  **({"creationflags": subprocess.CREATE_NO_WINDOW} if hasattr(
                                      subprocess, "CREATE_NO_WINDOW") else {}))
        try:
            seen = eventually(lambda: jsonl(entered), "handler entered before CLI exit")
            assert len(seen) == 1
            mid = seen[0]["message_id"]
            eventually(lambda: [row[0] for row in state(lab.db, mid)["live"]] == ["started"],
                       "real Started on durable ledger")
            before = state(lab.db, mid)
            policy = query(lab.db, "SELECT policy FROM messages WHERE message_id=?", (mid,))
            assert policy == [("durable",)]
            assert caller.poll() is None and not release.exists() and not effect.exists()
            assert len(before["outbox"]) == 1 and not before["audit"]
            caller.kill()
            code = caller.wait(timeout=10)
            assert code != 0 and caller.poll() == code
            assert lab.p is kernel and kernel.poll() is None and route_count(lab, target) == 1
            assert state(lab.db, mid) == before and not effect.exists()
            release.touch(exist_ok=False)
            terminal = eventually(lambda: state(lab.db, mid)["audit"], "authoritative terminal after CLI exit")
            assert len(terminal) == 1 and terminal[0][0] == "completed"
            assert json.loads(terminal[0][1]) == expected
            assert jsonl(entered) == jsonl(effect) == [{"message_id": mid}]
            final = state(lab.db, mid)
            assert not final["live"] and not final["outbox"]
            control = require(lab.call(target, "Finish", {}), "completed")
            new = control["message_id"]
            assert new != mid and control["target"] == target and control["data"] == expected
            assert jsonl(entered) == jsonl(effect) == [{"message_id": mid}, {"message_id": new}]
            ledger = snapshot(lab.db)
            assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"]
            return {"prior_status": "started", "policy": "durable", "cli_exit": code, "message_id": mid,
                    "target": target, "terminal": "completed", "effect_count_for_original": 1,
                    "fresh_cli_reply": {"message_id": new, "data": control["data"]}}
        finally:
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)
