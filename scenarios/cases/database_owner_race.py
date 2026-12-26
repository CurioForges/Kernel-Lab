"""Test exclusive ownership of one synthetic durable ledger across native processes."""
import json
import subprocess
import sys
import time
import uuid
from contextlib import ExitStack, contextmanager

from oracles.ledger import executions, query, snapshot
from oracles.recovery import recovered, unchanged
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "database_owner_race",
    "title": "Exclusive database ownership during service and concurrent crash recovery",
    "families": ["D14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "oracles/ledger.py", "oracles/recovery.py",
                "scenarios/terminal_delete_fixture.py", "oracles/transaction_fault.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}

OWNER_ERROR = "cannot acquire exclusive kernel database owner"


def check_race(healthy, rejected):
    assert len(healthy) <= 1, "more than one healthy kernel for the same database"
    for attempt in rejected:
        if attempt["exit"] in (None, 0):
            raise AssertionError("contender ran or exited successfully instead of rejecting")
        if OWNER_ERROR not in attempt["log"]:
            raise RuntimeError("contender did not give the database ownership diagnostic")
    assert len(healthy) == 1 and len(rejected) == 1, (healthy, rejected)


def stop_child(process):
    if process.poll() is None:
        process.kill()
        process.wait(timeout=10)


@contextmanager
def contender(lab, label):
    pipe = "atl-lab-" + uuid.uuid4().hex[:20]
    path = lab.root / f"{label}.log"
    with path.open("wb") as log:
        process = subprocess.Popen([str(lab.args.kernel), "--control-pipe", pipe,
            "--control-token", lab.token, "--db", str(lab.db),
            "--root", str(lab.root / f"{label}-objects"), "--headless"],
            cwd=lab.root, env=lab.env, stdout=log, stderr=log,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32"
               else {"start_new_session": True}))
        try:
            yield (label, process, pipe, path)
        finally:
            stop_child(process)


def rejection(lab, child):
    label, process, _, path = child
    return {"label": label, "exit": process.poll(),
            "log": path.read_text(errors="replace").replace(lab.token, "[redacted]")}


def started_record(lab, caller):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline and caller.poll() is None:
        rows = [r for r in executions(lab.root) if r["id"] == "ownership-interrupted"]
        if len(rows) == 1:
            mid = rows[0]["message_id"]
            record = state(lab.db, mid)
            if [r[0] for r in record["live"]] == ["started"] and len(record["outbox"]) == 1:
                return mid, record
        time.sleep(0.04)
    raise RuntimeError("did not reach Started with independent handler entry and real outbox")


def run(lab):
    _, attach = lab.attach("worker0")
    old_worker_pid = attach["data"]["pid"]
    old_kernel = lab.p
    first = require(lab.echo("original-owner"), "completed")
    def audit():
        return query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    with (lab.root / "ownership-interrupted.log").open("wb") as out:
        args = lab.call_args("worker0.echo", "Echo", {"id": "ownership-interrupted", "mode": "sleep"})
        caller = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                                  stdout=out, stderr=out)
        try:
            mid, before = started_record(lab, caller)
            with contender(lab, "while-owned") as attempt:
                try:
                    attempt[1].wait(timeout=8)
                except subprocess.TimeoutExpired:
                    if lab.cli("control", "ping", "--pipe", attempt[2], timeout=3)[0] == 0:
                        raise AssertionError("second kernel served while the first owned the database")
                    raise RuntimeError("second kernel neither rejected nor became ready") from None
                active_rejection = rejection(lab, attempt)
                lab.save(lab.root / "active-owner-rejection.json", active_rejection)
                check_race(["original"], [active_rejection])
            unchanged(before, state(lab.db, mid))
            second = require(lab.echo("still-original-owner"), "completed")
            original_audit = audit()
            assert len(original_audit) == 2 and {r[0] for r in original_audit} == {first["message_id"], second["message_id"]}
            assert all(r[2] == "completed" for r in original_audit)
            assert lab.p.poll() is None and caller.poll() is None, "original process/request changed"
            lab.save(lab.root / "before-owner-exit.json", {"kernel_pid": old_kernel.pid,
                     "worker_pid": old_worker_pid, "message_id": mid, "state": before,
                     "audit": original_audit, "receipts": [first, second]})
            termination = abort_owned_kernel(lab, "exclusive owner with a verified live Started delivery")
            wait_for(lambda: not has_running_pid(old_worker_pid), "old owned worker exited")
            assert old_kernel.poll() is not None
            lab.save(lab.root / "owner-exit.json", {"kernel_pid": old_kernel.pid,
                     "kernel_exit": old_kernel.returncode, "worker_pid": old_worker_pid,
                     "worker_exited": True, "termination": termination})
        finally:
            if caller.poll() is None:
                try:
                    caller.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    stop_child(caller)

    # Launch the two processes before polling either endpoint; no ordering assumption.
    with ExitStack() as stack:
        candidates = [stack.enter_context(contender(lab, f"race-{i}")) for i in range(2)]
        alive = [c[1].poll() is None for c in candidates]
        # The first process must still be alive after the second has launched.
        # This witnesses overlapping contender lifetimes, not simultaneous internal recovery.
        assert alive[0], "first contender exited before second was launched"
        assert len({c[1].pid for c in candidates} | {old_kernel.pid}) == 3
        lab.save(lab.root / "race-overlap.json", {"pids": [c[1].pid for c in candidates],
                 "first_alive_after_second_launch": alive[0], "old_kernel_exited": old_kernel.poll() is not None})
        healthy = []
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            healthy = [c for c in candidates if c[1].poll() is None
                       and lab.cli("control", "ping", "--pipe", c[2], timeout=3)[0] == 0]
            if len(healthy) > 1 or (healthy and any(c[1].poll() is not None for c in candidates)):
                break
            if all(c[1].poll() is not None for c in candidates):
                break
            time.sleep(0.04)
        failures = [rejection(lab, c) for c in candidates if c[1].poll() is not None]
        lab.save(lab.root / "owner-race-checks.json",
                 {"healthy": [c[0] for c in healthy], "rejected": failures, "interrupted_message_id": mid})
        if len(healthy) < 1 and len(failures) != 2:
            raise RuntimeError("could not establish a healthy or exited contender")
        if len(healthy) == 1 and not failures:
            raise RuntimeError("other contender did not exit, but never answered its health probe")
        check_race([c[0] for c in healthy], failures)
        label, lab.p, lab.pipe, _ = healthy[0]
        lab.names.clear()
        try:
            lab.attach("worker0", "winner")
            fresh = require(lab.echo("after-owner-recovery"), "completed")
            assert audit()[:2] == original_audit
            assert len(audit()) == 4
            lab.save(lab.root / "winner-authority.json", {"winner_pid": lab.p.pid, "winner": label,
                     "fresh": fresh, "audit": audit()})
            final = state(lab.db, mid)
            recovered(final, executions(lab.root), mid)
            ledger = snapshot(lab.db)
            assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
            assert ledger["live"] == ledger["outbox"] == 0, ledger
            return {"active_owner_rejection": active_rejection, "winning_contender": label,
                    "race_rejection": failures[0], "recovery": json.loads(final["audit"][0][1]),
                    "ledger": ledger}
        finally:
            lab.close()
