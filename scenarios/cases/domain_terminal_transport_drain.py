"""Real EOF must not erase the complete terminal frame queued before it."""
import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from oracles.ledger import jsonl, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "domain_terminal_transport_drain", "title": "Complete tail receipt survives natural exit and IPC EOF",
    "families": ["J09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/tail_receipt_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py"],
}


def wait_for(probe, title, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = probe()
        if value:
            return value
        time.sleep(.03)
    raise RuntimeError("required transport checkpoint missing: " + title)


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/tail_receipt_probe.py"
    lab.attach("worker0")
    samples = {}
    for role, behavior in (("tailnatural", "natural"), ("taileof", "eof")):
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role, behavior], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"tail fixture attach failed: {reply}")
        lab.names.add(role)
        pid = reply["data"]["pid"]
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".finish", "--json")[1]
                 .get("data", {}).get("count"), role + " active")
        with ExitStack() as stack:
            held = None
            if behavior == "eof":
                out = lab.root / "held-result.json"
                stream = stack.enter_context(out.open("wb"))
                err = stack.enter_context(out.with_suffix(".stderr").open("wb"))
                args = lab.call_args(role + ".finish", "Finish", {"mode": "held"})
                held = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                                        stdout=stream, stderr=err)
                def cleanup():
                    if held.poll() is None:
                        held.kill()
                        held.wait(timeout=5)
                stack.callback(cleanup)
                first = wait_for(lambda: next(iter(jsonl(lab.root / f"{role}-entries.jsonl")), None),
                                 "held handler independent execution")
                hid = first["id"]
                wait_for(lambda: [r[0] for r in state(lab.db, hid)["live"]] == ["started"],
                         "held message durable Started")
            tail = require(lab.call(role + ".finish", "Finish", {"mode": "tail"}), "completed")
            expected = {"proof": "tail-" + role, "payload": "z" * 4096}
            assert tail["data"] == expected
            terminal = state(lab.db, tail["message_id"])
            assert not terminal["live"] and not terminal["outbox"]
            assert [(r[0], json.loads(r[1])) for r in terminal["audit"]] == [("completed", expected)]
            if behavior == "eof":
                marker = lab.root / (role + "-closed-output")
                wait_for(lambda: marker.exists() and marker.read_text() == str(pid), "post-EOF process witness")
                rc = held.wait(timeout=12)
                value = require((rc, json.loads(out.read_text(encoding="utf-8"))), "execution_failed")
                assert value["message_id"] == hid
                failure = state(lab.db, hid)
                assert not failure["live"] and not failure["outbox"]
                assert [r[0] for r in failure["audit"]] == ["execution_failed"]
                assert value["data"].get("error") == "target_domain_faulted", value
                assert value["data"].get("execution_outcome") == "unknown", value
                assert json.loads(failure["audit"][0][1]) == value["data"], failure
            expected_modes = ["tail"] if held is None else ["held", "tail"]
            assert [r["mode"] for r in jsonl(lab.root / f"{role}-entries.jsonl")] == expected_modes
        wait_for(lambda: not has_running_pid(pid), role + " process exit")
        require(lab.call(role + ".finish", "Finish", {"mode": "not-delivered"}), "target_invalid")
        require(lab.echo("survivor-" + role), "completed")
        samples[behavior] = {"tail_committed_once": True, "process_reaped": True,
                             "previous_started_failed": held is not None}
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0, ledger
    assert not ledger["duplicate_terminal"]
    return samples
