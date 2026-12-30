"""A documented Linux smoke boot returns normally, releasing its exclusively owned test ledger."""
import json
import re
import subprocess
import sys
from pathlib import Path

from oracles.ledger import executions, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {"id": "linux_smoke_exit_database_owner", "title": "Linux documented smoke exit releases database ownership",
        "families": ["A09"], "scope": "partial family sample", "platforms": ["linux"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                    "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                    "scenarios/cases/delivery_policy_trajectories.py"]}


def run(lab):
    lab.close()
    lab.db = lab.root / "smoke-owned.db"
    assert not lab.db.exists()
    config = lab.root / "smoke-boot.json"
    script = Path(__file__).resolve().parents[2] / "domains/python/probe.py"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"),
                      "domains": [{"domain_id": "worker0", "command": sys.executable,
                                   "working_dir": str(lab.root), "args": [str(script), "worker0", "smoke", str(lab.root)],
                                   "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}]})
    # The frozen release explicitly documents --smoke-test as boot, register, then exit.
    with subprocess.Popen([str(lab.args.kernel), "--config", str(config), "--smoke-test"],
                          cwd=lab.root, env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          start_new_session=True) as owner:
        try:
            output, _ = owner.communicate(timeout=15)
        finally:
            if owner.poll() is None:
                owner.kill()
                owner.communicate(timeout=5)
    raw = output.decode("utf-8", errors="replace")
    (lab.root / "smoke-output.log").write_text(raw, encoding="utf-8")
    assert owner.returncode == 0 and "[SmokeTest] Variant smoke test PASSED (registration verified)!" in raw
    child, = re.findall(r"\[SmokeTest\] Spawned domain 'worker0' \(pid=(\d+)\)", raw)
    assert "All configured domains Active! Registered routes:" in raw and '"worker0.echo"' in raw
    child = int(child)
    assert not has_running_pid(owner.pid)
    wait_for(lambda: not has_running_pid(child), "smoke-owned worker exited")
    db = lab.db.resolve(strict=True)
    original_stat = db.stat()
    assert executions(lab.root) == [] and query(db, "SELECT message_id FROM audit") == []
    before = snapshot(db)
    assert before["integrity"] == [("ok",)] and before["live"] == before["outbox"] == 0
    lab.save(lab.root / "released-owner.json", {"kernel_pid": owner.pid, "kernel_exit": owner.returncode,
              "registered_worker_pid": child, "worker_exited": True, "db_inode": original_stat.st_ino,
              "db_device": original_stat.st_dev, "before": before})
    # Same physical DB, independently booted ordinary host after the documented exit.
    lab.start()
    assert lab.p.pid != owner.pid and db.samefile(lab.db)
    assert (db.stat().st_dev, db.stat().st_ino) == (original_stat.st_dev, original_stat.st_ino)
    rc, attached = lab.attach("worker0", "fresh")
    assert rc == 0 and attached["data"]["pid"] != child
    reply = require(lab.echo("after-smoke-exit"), "completed")
    mid = reply["message_id"]
    assert reply["data"] == {"id": "after-smoke-exit", "role": "worker0", "generation": "fresh"}
    assert executions(lab.root) == [{"id": "after-smoke-exit", "role": "worker0", "generation": "fresh", "message_id": mid, "mode": "echo"}]
    row, = query(db, "SELECT message_id,target,status,data FROM audit")
    assert row[:3] == (mid, "worker0.echo", "completed") and json.loads(row[3]) == reply["data"]
    final = snapshot(db)
    assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0
    lab.save(lab.root / "new-owner.json", {"pid": lab.p.pid, "worker_pid": attached["data"]["pid"],
              "db_inode": db.stat().st_ino, "db_device": db.stat().st_dev, "reply": reply})
    return {"exit_mode": "documented_smoke_test_process_exit", "old_owner_exit": 0,
            "old_worker_exited": True, "same_physical_db": True, "fresh_completed": 1}

