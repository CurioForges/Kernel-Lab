"""Normal path spellings share one live durable database owner."""
import json
import subprocess
import sys
import uuid

from oracles.ledger import jsonl, query
from oracles.recovery import unchanged
from scenarios.cases.source_disconnect import attach, eventually
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "database_canonical_owner",
    "title": "Same-file canonical path spellings cannot open a second live owner",
    "families": ["A09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "oracles/recovery.py", "scenarios/cases/source_disconnect.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py", "scenarios/terminal_delete_fixture.py"],
}
OWNER_ERROR = "cannot acquire exclusive kernel database owner"


def process_options():
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}


def run(lab):
    db = lab.db
    folder = lab.root / "walk"
    folder.mkdir()
    other = folder / ".." / db.name
    assert str(other) != str(db) and other.samefile(db)
    owner = lab.p
    attach(lab, "source", "begin", "original")
    attach(lab, "target", "finish", "original")
    entered = lab.root / "target-original-entered.jsonl"
    effect = lab.root / "target-original-effect.jsonl"
    gate = lab.root / "release-worker"
    attempts = []
    with (lab.root / "owner-source-call.log").open("wb") as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.begin", "Begin", {})],
                                  cwd=lab.root, env=lab.env, stdout=out, stderr=out, **process_options())
        try:
            mid = eventually(lambda: next((r["message_id"] for r in jsonl(entered)), None), "target entered")
            eventually(lambda: [r[0] for r in state(db, mid)["live"]] == ["started"], "persisted Started")
            before = state(db, mid)
            assert len(before["outbox"]) == 1 and not before["audit"] and not effect.exists()
            for spelling, contender_db in (("same", db), ("canonically_equivalent", other)):
                pipe = "atl-lab-owner-" + uuid.uuid4().hex[:18]
                args = ["--db", str(contender_db), "--root", str(lab.root / ("candidate-" + spelling)),
                        "--control-pipe", pipe, "--control-token", lab.token, "--headless"]
                process = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root,
                                           env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           **process_options())
                try:
                    output, _ = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    output, _ = process.communicate(timeout=5)
                    lab.save(lab.root / "contender-unexpected.json",
                             {"spelling": spelling, "output": output.decode(errors="replace").replace(lab.token, "[redacted]")})
                    raise AssertionError(f"{spelling} did not reject while the original owner was running") from None
                diagnostic = output.decode(errors="replace").replace(lab.token, "[redacted]")
                attempts.append({"spelling": spelling, "exit": process.returncode, "diagnostic": diagnostic})
                lab.save(lab.root / "contenders.json", attempts)
                assert process.returncode > 0 and OWNER_ERROR in diagnostic, attempts[-1]
                assert lab.p is owner and owner.poll() is None and lab.ctl("ping")[0] == 0
                assert caller.poll() is None and not effect.exists() and not gate.exists()
                unchanged(before, state(db, mid))
            gate.touch(exist_ok=False)
            caller.wait(timeout=10)
            assert caller.returncode == 0
            after = state(db, mid)
            assert not after["live"] and not after["outbox"]
            assert [(s, json.loads(d)) for s, d in after["audit"]] == [("completed", {"effect": "done"})]
            assert jsonl(entered) == jsonl(effect) == [{"message_id": mid}]
        finally:
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)
    abort_owned_kernel(lab, "release the owner after the gated request completed once")
    assert owner.poll() is not None
    lab.db = other
    lab.start()
    lab.attach("worker0", "newowner")
    fresh = require(lab.echo("fresh-owner-through-equivalent-path"), "completed")["message_id"]
    assert lab.p is not owner and lab.p.poll() is None
    assert fresh != mid and state(db, mid) == after
    assert query(db, "SELECT status FROM audit WHERE message_id=?", (fresh,)) == [("completed",)]
    assert jsonl(entered) == jsonl(effect) == [{"message_id": mid}]
    evidence = {"spelling_witness": "samefile on distinct paths", "rejections": [a["spelling"] for a in attempts],
                "started_outbox_unchanged": True, "original_id": mid, "fresh_id": fresh,
                "new_owner_served_after_verified_exit": True}
    lab.save(lab.root / "canonical-owner.json", evidence)
    return evidence
