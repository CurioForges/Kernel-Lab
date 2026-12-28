"""Observe actual owned database descriptors and owner lock during normal REPL shutdown."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from oracles.ledger import query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.linux_repl_documented_drop import exact_demo

FROZEN = "ab9780cb1f42c665a1dec819b45ff2c82da157d9"
CASE = {
    "id": "linux_repl_file_handle_release",
    "title": "Native Linux normal REPL exit releases actual file descriptors and database ownership lock",
    "families": ["J11"], "scope": "partial family sample", "platforms": ["linux"],
    "sources": ["controller/lab.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py",
                "scenarios/cases/linux_repl_documented_drop.py"],
}


def owned_file_descriptors(pid, root):
    result = []
    directory = Path("/proc", str(pid), "fd")
    for fd in directory.iterdir():
        try:
            link = Path(os.readlink(fd))
            if not link.is_absolute() or link.parent != root:
                continue
            info = fd.stat()
        except FileNotFoundError:
            continue
        result.append({"fd": int(fd.name), "name": link.name, "device": [os.major(info.st_dev), os.minor(info.st_dev)], "inode": info.st_ino})
    return sorted(result, key=lambda x:x["fd"])


def matching_locks(identity):
    result = []
    for line in Path("/proc/locks").read_text(encoding="utf8").splitlines():
        parts = line.split()
        if len(parts) < 8 or parts[1] == "->":
            continue
        try:
            dev1,dev2,inode = parts[5].split(":")
            same = [int(dev1,16),int(dev2,16)] == identity["device"] and int(inode)==identity["inode"]
        except ValueError:
            continue
        if same:
            result.append({"kind":parts[1],"mode":parts[3],"pid":int(parts[4]),"device":identity["device"],"inode":identity["inode"]})
    return result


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
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True) as owner:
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
            children = subprocess.check_output(
                ["ps", "--ppid", str(owner.pid), "-o", "pid=,args="], text=True).splitlines()
            owned = {}
            for line in children:
                pid, args = line.strip().split(maxsplit=1)
                for name, script in (("order", "domains/order_domain.py"),
                                     ("inventory", "domains/inventory_domain.js")):
                    if script in args:
                        assert name not in owned
                        owned[name] = {"pid": int(pid), "args": args}
            assert set(owned) == {"order", "inventory"} and all(
                has_running_pid(row["pid"]) for row in owned.values()), owned
            before = owned_file_descriptors(owner.pid, root)
            assert any(x["name"] == "repl.db" for x in before), before
            lock, = [x for x in before if x["name"] == "repl.db.kernel-owner.lock"]
            locks = matching_locks(lock)
            assert any(x["pid"] == owner.pid and x["mode"] == "WRITE" for x in locks), locks
            lab.save(root / "file-handles-before.json", {"owner_pid":owner.pid,"descriptors":before,"lock":lock,"matching_locks":locks})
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
            after_work=owned_file_descriptors(owner.pid,root)
            assert lock in after_work and any(x["pid"]==owner.pid and x["mode"]=="WRITE" for x in matching_locks(lock))
            lab.save(root/"file-handles-after-work.json",after_work)
            select("0")
            assert owner.wait(timeout=15) == 0
            assert "正在关闭 Atelier Kernel 并回收所有托管子进程" in contents()
            wait_for(lambda: not any(has_running_pid(row["pid"]) for row in owned.values()),
                     "normal REPL child exit")
            assert not has_running_pid(owner.pid)
            # Retained lock identity is a specific actual OS resource, not only PID absence.
            wait_for(lambda: not matching_locks(lock), "owner file lock gone")
            fd_directory=Path("/proc", str(owner.pid), "fd")
            assert not fd_directory.exists()
            lock_file=root/lock["name"]
            stat=lock_file.stat()
            assert [os.major(stat.st_dev),os.minor(stat.st_dev)]==lock["device"] and stat.st_ino==lock["inode"]
            lab.save(root/"file-handles-after.json",{"owner_pid":owner.pid,"descriptor_directory_absent":True,"matching_locks":matching_locks(lock),"same_lock_file_retained":True,"lock_identity":lock})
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
            "owned_children_exited": 2, "completed_audits": 2, "frozen_demo_files": len(hashes), "actual_file_handles_observed": len(before), "owner_file_lock_released": True}
