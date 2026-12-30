"""Observe native Windows owned file handles and release of the actual database-owner lock."""
import json
import ctypes
from ctypes import wintypes
import psutil
import os
from pathlib import Path
import re
import subprocess

from oracles.ledger import query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for

from scenarios.cases.linux_repl_documented_drop import FROZEN, exact_demo

CASE = {
    "id": "windows_repl_file_handle_release",
    "title": "Native Windows REPL normal exit releases observed file handles and database ownership lock",
    "families": ["J11"], "scope": "partial family sample", "platforms": ["windows"],
    "sources": ["controller/lab.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py",
                "scenarios/cases/linux_repl_documented_drop.py"],
}


def owned_files(pid, root):
    process = psutil.Process(pid)
    files = []
    for item in process.open_files():
        path = Path(item.path)
        if path.parent == root:
            stat = path.stat()
            files.append({"name": path.name, "device": stat.st_dev, "inode": stat.st_ino})
    return {"pid": pid, "process_start": process.create_time(),
            "handle_count": process.num_handles(),
            "files": sorted(files, key=lambda x: x["name"])}


def probe_owner_lock(path):
    import msvcrt
    # Ordinary nonblocking exclusive lock on the first byte of the isolated
    # test's existing ownership file. Never write or change its contents.
    class OVERLAPPED(ctypes.Structure):
        _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                    ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                    ("hEvent", wintypes.HANDLE)]
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    signature = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                 wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(OVERLAPPED)]
    api.LockFileEx.argtypes = signature
    api.LockFileEx.restype = wintypes.BOOL
    api.UnlockFileEx.argtypes = signature[:1] + signature[2:]
    api.UnlockFileEx.restype = wintypes.BOOL
    with path.open("r+b") as file:
        handle = msvcrt.get_osfhandle(file.fileno())
        overlap = OVERLAPPED()
        ctypes.set_last_error(0)
        acquired = bool(api.LockFileEx(handle, 3, 0, 1, 0, ctypes.byref(overlap)))
        error = 0 if acquired else ctypes.get_last_error()
        if acquired:
            assert api.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlap))
        info = os.fstat(file.fileno())
        return {"acquired": acquired, "winerror": error,
                "device": info.st_dev, "inode": info.st_ino, "size": info.st_size}


def run(lab):
    assert lab.args.build_sha == FROZEN
    lab.close()
    root = lab.root / "repl"
    root.mkdir()
    hashes = exact_demo(root)
    lab.save(root / "demo-source-hashes.json", hashes)
    db = root / "repl.db"
    config = root / "config.json"
    lab.save(config, {"db_path": str(db), "project_root": str(root / "objects"), "domains": []})
    log = root / "repl.log"
    command = [str(lab.args.kernel), "--config", str(config), "--cli"]
    with log.open("wb") as output, subprocess.Popen(
            command, cwd=root, env=lab.env, stdin=subprocess.PIPE,
            stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW) as owner:
        def contents():
            return log.read_text(encoding="utf-8", errors="replace")

        def wait_prompt(n):
            wait_for(lambda: contents().count("请输入选项编号") >= n,
                     "REPL prompt " + str(n))

        def select(choice):
            owner.stdin.write((choice + "\n").encode())
            owner.stdin.flush()

        try:
            wait_prompt(1)
            select("1")
            wait_prompt(2)
            active = contents()
            assert "order.create" in active and "inventory.deduct" in active, active
            assert re.search(r"域 \[order\s*\].*Some\(Active\)", active), active
            assert re.search(r"域 \[inventory\s*\].*Some\(Active\)", active), active
            # Observe only direct children of this isolated REPL process.
            query_children = (
                "Get-CimInstance Win32_Process -Filter 'ParentProcessId="
                + str(owner.pid) + "' | Select-Object ProcessId,ParentProcessId,CommandLine "
                "| ConvertTo-Json -Compress -AsArray"
            )
            # Windows PowerShell 5 does not support ConvertTo-Json -AsArray.
            query_children = query_children.replace(" -AsArray", "")
            raw = subprocess.check_output(["powershell", "-NoProfile", "-Command",
                                           query_children], text=True)
            children = json.loads(raw)
            if isinstance(children, dict):
                children = [children]
            lab.save(root / "direct-children.json", children)
            owned = {}
            for row in children:
                args = row.get("CommandLine") or ""
                for name, script in (("order", "order_domain.py"),
                                     ("inventory", "inventory_domain.js")):
                    if script in args:
                        assert name not in owned and row["ParentProcessId"] == owner.pid
                        owned[name] = {"pid": row["ProcessId"], "args": args}
            assert set(owned) == {"order", "inventory"} and all(
                has_running_pid(row["pid"]) for row in owned.values()), owned
            lock_path = root / "repl.db.kernel-owner.lock"
            before = owned_files(owner.pid, root)
            held = probe_owner_lock(lock_path)
            lab.save(root / "file-handles-before.json", {"observation": before, "lock": held})
            assert held["acquired"] is False and held["winerror"] == 33, held
            assert any(x["name"] == "repl.db" for x in before["files"]), before
            assert any(x["name"] == lock_path.name and x["inode"] == held["inode"]
                       and x["device"] == held["device"] for x in before["files"]), before
            select("2")
            wait_prompt(3)
            select("3")
            wait_prompt(4)
            rows = query(db, "SELECT message_id,target,status,data FROM audit "
                             "WHERE target IN ('order.create','inventory.deduct') ORDER BY target")
            assert len(rows) == 2 and {r[1] for r in rows} == {"order.create", "inventory.deduct"}, rows
            assert all(r[2] == "completed" and json.loads(r[3]) == {"ok": True} for r in rows), rows
            assert all(r[0] in contents() for r in rows)
            assert all(has_running_pid(row["pid"]) for row in owned.values())
            after_work = owned_files(owner.pid, root)
            still_held = probe_owner_lock(lock_path)
            lab.save(root / "file-handles-after-work.json", {"observation": after_work, "lock": still_held})
            assert still_held == held
            assert any(x["name"] == lock_path.name and x["inode"] == held["inode"]
                       for x in after_work["files"]), after_work
            select("0")
            assert owner.wait(timeout=15) == 0
            assert "正在关闭 Atelier Kernel 并回收所有托管子进程" in contents()
            wait_for(lambda: not any(has_running_pid(row["pid"]) for row in owned.values()),
                     "normal REPL child exit")
            assert not has_running_pid(owner.pid)
            released = probe_owner_lock(lock_path)
            lab.save(root / "file-handles-after.json", {"owner_pid": owner.pid,
                     "owner_exited": True, "lock": released})
            assert released["acquired"] and released["winerror"] == 0
            assert all(released[k] == held[k] for k in ("device", "inode", "size"))
        finally:
            if owner.poll() is None:
                owner.kill()
                owner.wait(timeout=5)
    final = snapshot(db)
    assert final["integrity"] == [("ok",)] and not final["duplicate_terminal"]
    assert final["live"] == final["outbox"] == 0
    assert query(db, "SELECT message_id,target,status,data FROM audit "
                     "WHERE target IN ('order.create','inventory.deduct') ORDER BY target") == rows
    lab.save(root / "repl-witness.json", {"owner_pid": owner.pid, "exit": owner.returncode,
              "children": owned, "menu": ["1","2","3","0"], "audit": rows,
              "all_children_exited": True, "final": final})
    return {"entry": "documented_repl_menu_exit", "owner_exit": 0,
            "owned_children_exited": 2, "completed_audits": 2, "frozen_demo_files": len(hashes), "actual_file_handles_observed": len(before["files"]), "owner_file_lock_released": True}
