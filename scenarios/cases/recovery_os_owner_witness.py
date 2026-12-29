"""Observe OS ownership across a real isolated database recovery."""
import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from oracles.ledger import executions, query, snapshot
from oracles.recovery import recovered, unchanged
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel
from scenarios.cases.database_owner_race import contender, rejection, check_race, started_record, stop_child
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "recovery_os_owner_witness", "title": "Actual database owner lock transfers to the recovery winner",
    "families": ["D14"], "scope": "partial family sample", "platforms": ["windows", "linux"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py", "oracles/ledger.py", "oracles/recovery.py",
                "scenarios/terminal_delete_fixture.py", "oracles/transaction_fault.py",
                "scenarios/cases/database_owner_race.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/cases/linux_repl_file_handle_release.py",
                "scenarios/cases/windows_repl_file_handle_release.py", "scenarios/cases/linux_repl_documented_drop.py"],
}


def lock_observation(path, pid):
    import os
    if sys.platform == "win32":
        from scenarios.cases.windows_repl_file_handle_release import owned_files, probe_owner_lock
        probe = probe_owner_lock(path)
        identity = {k: probe[k] for k in ("device", "inode", "size")}
        if pid is None:
            assert probe["acquired"] is True and probe["winerror"] == 0, probe
            return {"identity": identity, "pid": None, "probe": probe}
        assert probe["acquired"] is False and probe["winerror"] == 33, probe
        files = owned_files(pid, path.parent)
        found = [x for x in files["files"] if x["name"] == path.name
                 and x["device"] == identity["device"] and x["inode"] == identity["inode"]]
        assert found, files
        return {"identity": identity, "pid": pid, "probe": probe, "matching_files": found,
                "process_start": files["process_start"]}
    from scenarios.cases.linux_repl_file_handle_release import owned_file_descriptors, matching_locks
    info = path.stat()
    identity = {"device": [os.major(info.st_dev), os.minor(info.st_dev)], "inode": info.st_ino, "size": info.st_size}
    locks = matching_locks(identity)
    if pid is None:
        assert not locks, locks
        return {"identity": identity, "pid": None, "locks": locks}
    found = [f for f in owned_file_descriptors(pid, path.parent) if f["name"] == path.name
             and f["device"] == identity["device"] and f["inode"] == identity["inode"]]
    assert found and len(locks) == 1 and locks[0]["pid"] == pid and locks[0]["mode"] == "WRITE", (found, locks)
    return {"identity": identity, "pid": pid, "locks": locks, "matching_files": found}


def run(lab):
    path = Path(str(lab.db.resolve(strict=True)) + ".kernel-owner.lock")
    original = lab.p
    _, attached = lab.attach("worker0")
    worker_pid = attached["data"]["pid"]
    prior = require(lab.echo("owner-before"), "completed")
    def audit():
        return query(lab.db, "SELECT message_id,target,status,data FROM audit ORDER BY id")
    before_audit = audit()
    assert len(before_audit) == 1 and before_audit[0][0] == prior["message_id"]
    with (lab.root / "interrupted.log").open("wb") as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("worker0.echo", "Echo", {
            "id": "ownership-interrupted", "mode": "sleep"})], cwd=lab.root, env=lab.env, stdout=out, stderr=out)
        try:
            mid, pending = started_record(lab, caller)
            before = lock_observation(path, original.pid)
            assert original.poll() is None and caller.poll() is None
            lab.save(lab.root / "original-owner.json", {"lock": before, "pending": pending, "prior": before_audit, "mid": mid})
            termination = abort_owned_kernel(lab, "ordinary isolated Started delivery at verified OS owner")
            wait_for(lambda: not has_running_pid(worker_pid), "old worker exited")
            assert original.poll() is not None
            unlocked = lock_observation(path, None)
            assert unlocked["identity"] == before["identity"]
            unchanged(pending, state(lab.db, mid))
            lab.save(lab.root / "released-owner.json", {"lock": unlocked,"old_pid": original.pid,"old_exit": original.returncode,"termination":termination})
        finally:
            if caller.poll() is None:
                try: caller.wait(timeout=5)
                except subprocess.TimeoutExpired: stop_child(caller)
    with ExitStack() as stack:
        candidates = [stack.enter_context(contender(lab, f"recovery-{i}")) for i in range(2)]
        assert candidates[0][1].poll() is None
        lab.save(lab.root / "contenders.json", {"pids": [x[1].pid for x in candidates],"first_alive_after_second_launch":True})
        def winner_and_loser():
            healthy = [x for x in candidates if x[1].poll() is None and lab.cli("control", "ping", "--pipe", x[2], timeout=3)[0]==0]
            rejected = [rejection(lab,x) for x in candidates if x[1].poll() is not None]
            if len(healthy)==1 and len(rejected)==1:
                check_race([x[0] for x in healthy],rejected)
                return healthy[0],rejected[0]
            assert len(healthy)<2 and len(rejected)<2, (healthy,rejected)
        winner, loser = wait_for(winner_and_loser,"one recovered owner and one rejected contender")
        lab.p, lab.pipe = winner[1], winner[2]
        lab.names.clear()
        try:
            current = lock_observation(path, lab.p.pid)
            assert current["identity"] == before["identity"] and lab.p.pid != original.pid
            terminal = state(lab.db,mid)
            recovered(terminal,executions(lab.root),mid)
            assert audit()[:1]==before_audit
            lab.save(lab.root / "recovered-owner.json", {"lock":current,"rejection":loser,"terminal":terminal,"prior":before_audit})
            lab.attach("worker0","winner")
            fresh=require(lab.echo("owner-after"),"completed")
            after=lock_observation(path,lab.p.pid)
            assert after["identity"]==before["identity"] and audit()[:1]==before_audit and len(audit())==3
            assert len(executions(lab.root))==3
            ledger=snapshot(lab.db)
            assert ledger["integrity"]==[("ok",)] and ledger["live"]==ledger["outbox"]==0 and not ledger["duplicate_terminal"]
            lab.save(lab.root / "final-owner.json",{"lock":after,"fresh":fresh,"audit":audit(),"ledger":ledger})
            return {"original_pid":original.pid,"recovery_pid":lab.p.pid,"interrupted_id":mid,"prior_id":prior["message_id"],"fresh_id":fresh["message_id"],"same_lock_identity":True}
        finally:
            lab.close()
