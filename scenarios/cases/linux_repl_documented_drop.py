"""Native Linux REPL menu exit exercises the normal owned-kernel Drop path."""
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

FROZEN = "ab9780cb1f42c665a1dec819b45ff2c82da157d9"
DEMO_FILES = (
    "domains/order_domain.py", "domains/inventory_domain.js",
    "domains/atelier_sdk.py", "domains/atelier_sdk.js",
    "sdk/python/atelier_sdk/__init__.py", "sdk/nodejs/index.js",
    "sdk/nodejs/package.json", "sdk/nodejs/vfs-loader.mjs",
    "sdk/nodejs/vfs-hooks.mjs", "sdk/nodejs/vfs-shim.mjs",
)
CASE = {
    "id": "linux_repl_documented_drop",
    "title": "Native Linux REPL normal exit releases the owned demo domains",
    "families": ["J11"], "scope": "partial family sample", "platforms": ["linux"],
    "sources": ["controller/lab.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def exact_demo(root):
    source = Path(os.environ["LAB_FROZEN_KERNEL_SOURCE"]).resolve(strict=True)
    assert subprocess.check_output(["git", "-C", str(source), "rev-parse",
                                    FROZEN + "^{commit}"], text=True).strip() == FROZEN
    hashes = {}
    for name in DEMO_FILES:
        ref = FROZEN + ":" + name
        raw = subprocess.check_output(["git", "-C", str(source), "show", ref])
        blob = subprocess.check_output(["git", "-C", str(source), "rev-parse", ref], text=True).strip()
        assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == blob
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        hashes[name] = {"blob": blob, "sha256": hashlib.sha256(raw).hexdigest()}
    return hashes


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
            select("0")
            assert owner.wait(timeout=15) == 0
            assert "正在关闭 Atelier Kernel 并回收所有托管子进程" in contents()
            wait_for(lambda: not any(has_running_pid(row["pid"]) for row in owned.values()),
                     "normal REPL child exit")
            assert not has_running_pid(owner.pid)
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
            "owned_children_exited": 2, "completed_audits": 2, "frozen_demo_files": len(hashes)}
