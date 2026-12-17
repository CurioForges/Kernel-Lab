"""Exercise the documented Windows host shutdown with a gated durable handler."""
import ctypes
from ctypes import wintypes
from contextlib import ExitStack
import json
import subprocess

from oracles.ledger import jsonl
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.recovery_fixture import state

CASE = {
    "id": "windows_orderly_shutdown_active_work",
    "title": "Windows host shutdown reclaims a domain with active work",
    "families": ["J11"], "scope": "partial family sample", "platforms": ["windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_contract_probe.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/recovery_fixture.py",
                "oracles/ledger.py"],
}


def run(lab):
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, args, ret in (
        ("OpenEventW", [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        ("OpenProcess", [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
        ("WaitForSingleObject", [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        ("SetEvent", [wintypes.HANDLE], wintypes.BOOL),
        ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
    ):
        function = getattr(api, name)
        function.argtypes, function.restype = args, ret
    rc, attached = lab.ctl("attach", "--spec", spec(lab, "old"))
    assert rc == 0, attached
    lab.names.add("worker")
    pid = attached["data"]["pid"]
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1]
             .get("data", {}).get("count") == 1, "worker available")
    with ExitStack() as stack:
        worker = api.OpenProcess(0x00100000, False, pid)
        assert worker, ctypes.get_last_error()
        stack.callback(api.CloseHandle, worker)
        event_name = f"Local\\AtelierKernelShutdown-{lab.p.pid}"
        event = wait_for(lambda: api.OpenEventW(2, False, event_name), "host shutdown event")
        stack.callback(api.CloseHandle, event)
        output = stack.enter_context((lab.root / "held-caller.txt").open("wb"))
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("worker.work", "Work", {"legacy": "held"})],
                                  cwd=lab.root, env=lab.env, stdout=output, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)

        def cleanup_caller():
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)

        stack.callback(cleanup_caller)
        entries = wait_for(lambda: jsonl(lab.root / "old-entered.jsonl"), "durable work entered")
        row, = entries
        mid = row["id"]
        def started():
            current = state(lab.db, mid)
            return current if [row[0] for row in current["live"]] == ["started"] else None

        pending = wait_for(started, "durable work Started")
        assert pending["outbox"] and not pending["audit"], pending
        assert api.WaitForSingleObject(worker, 0) == 258
        assert lab.p.poll() is None and caller.poll() is None
        assert not (lab.root / "old-effect.jsonl").exists()
        assert api.SetEvent(event), ctypes.get_last_error()
        assert lab.p.wait(timeout=15) == 0, "host must exit normally"
        assert api.WaitForSingleObject(worker, 0) == 0, "owned process still alive when host exited"
        assert caller.wait(timeout=10) != 0, "interrupted call must not report success"
        terminal = state(lab.db, mid)
        assert not any(r[0] == "completed" for r in terminal["audit"]), terminal
        assert not (lab.root / "release-old").exists() and not (lab.root / "old-effect.jsonl").exists()
        assert jsonl(lab.root / "old-entered.jsonl") == entries
        (lab.root / "shutdown-witness.json").write_text(
            json.dumps({"pid": pid, "kernel_pid": lab.p.pid, "mid": mid, "terminal": terminal}),
            encoding="utf-8")
    return {"trigger": "documented_windows_host_event", "kernel_exit_code": 0,
            "active_durable_handler": True, "owned_process_terminated": True,
            "handler_entries": 1, "business_effect_observed": False, "caller_success": False}
