"""A fresh isolated kernel can own the same database after orderly host exit."""
import ctypes
import subprocess
import uuid

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.database_canonical_owner import OWNER_ERROR, process_options
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "database_owner_orderly_exit", "title": "Database ownership released by orderly host exit",
    "families": ["A09"], "scope": "partial family sample", "platforms": ["windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/database_canonical_owner.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def request_exit(lab, owner):
    assert lab.p is owner and owner.poll() is None
    from ctypes import wintypes
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, args, ret in (
        ("OpenEventW", [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        ("SetEvent", [wintypes.HANDLE], wintypes.BOOL),
        ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
    ):
        function = getattr(api, name)
        function.argtypes, function.restype = args, ret
    event_name = f"Local\\AtelierKernelShutdown-{owner.pid}"
    handle = wait_for(lambda: api.OpenEventW(2, False, event_name), "isolated host shutdown event")
    try:
        assert api.SetEvent(handle), ctypes.get_last_error()
    finally:
        api.CloseHandle(handle)
    return "windows_host_event"


def run(lab):
    db = lab.db.resolve(strict=True)
    old = lab.p
    lab.attach("worker0", "old")
    ids = [require(lab.echo("before-exit"), "completed")["message_id"]]
    other_pipe = "atl-lab-" + uuid.uuid4().hex[:18]
    args = ["--db", str(db), "--root", str(lab.root / "contender-root"), "--control-pipe", other_pipe,
            "--control-token", lab.token, "--headless"]
    with subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **process_options()) as contender:
        try:
            output, _ = contender.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            contender.kill()
            contender.communicate(timeout=5)
            raise AssertionError("second owner did not reject while the first owner was alive") from None
    diagnostic = output.decode(errors="replace").replace(lab.token, "[redacted]")
    lab.save(lab.root / "owner-contender.json", {"exit": contender.returncode, "diagnostic": diagnostic})
    assert contender.returncode > 0 and OWNER_ERROR in diagnostic
    assert lab.ctl("ping")[0] == 0 and old.poll() is None
    method = request_exit(lab, old)
    assert old.wait(timeout=15) == 0
    assert lab.db.resolve(strict=True).samefile(db)
    lab.start()
    new = lab.p
    assert new is not old and new.pid != old.pid and new.poll() is None and old.poll() == 0
    lab.attach("worker0", "new")
    ids.append(require(lab.echo("after-exit"), "completed")["message_id"])
    assert len(set(ids)) == 2
    assert [(r["id"], r["generation"], r["message_id"])
            for r in jsonl(lab.root / "worker0-executions.jsonl")] == [
                ("before-exit", "old", ids[0]), ("after-exit", "new", ids[1])]
    for mid in ids:
        assert query(db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            ("worker0.echo", "completed")]
    witness = {"method": method, "old_pid": old.pid, "old_exit": old.returncode,
               "new_pid": new.pid, "contender_pid": contender.pid, "contender_exit": contender.returncode,
               "same_database": True, "receipts": ids}
    lab.save(lab.root / "owner-orderly-exit.json", witness)
    return witness
