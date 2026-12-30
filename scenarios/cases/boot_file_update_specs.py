"""Verify that a file-assembled domain reloads the boot spec or retains the live generation."""
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import executions
from scenarios.common import require

CASE = {
    "id": "boot_file_update_specs", "title": "File-assembled updates reload the boot file atomically",
    "families": ["J05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/boot_update_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.close()  # Replace the test's empty pipe host with a file-assembled host.
    fixture = Path(__file__).resolve().parents[2] / "domains/python"
    config = lab.root / "lab-boot.json"

    def spec(name, args):
        return {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                "args": args, "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    manager = spec("manager", [str(fixture / "boot_update_probe.py")])

    def write(worker="old", *, invalid_working_dir=False):
        domains = [manager]
        if worker is not None:
            domains.append(spec("worker0", [str(fixture / "probe.py"), "worker0", worker, str(lab.root)]))
        if invalid_working_dir:
            domains[-1]["working_dir"] = str(lab.root / "absent-working-directory")
        lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": domains})

    write()
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    with (lab.root / "kernel-config.log").open("ab") as log:
        lab.p = subprocess.Popen([str(lab.args.kernel), "--config", str(config), "--headless"],
                                 cwd=lab.root, env=lab.env, stdout=log, stderr=log, **flags)
    until = time.monotonic() + 15
    while True:
        if lab.p.poll() is not None:
            raise RuntimeError("file-assembled host exited during startup")
        rc, receipt = lab.cli(*lab.call_args("manager.exercise", "Exercise", {"operation": "inspect"}), timeout=5)
        if rc == 0:
            break
        if time.monotonic() >= until:
            raise RuntimeError("file-assembled manager was not reachable")
        time.sleep(.05)

    def api(operation):
        return require(lab.call("manager.exercise", "Exercise", {"operation": operation}), "completed")["data"]

    def identity():
        rows = api("inspect")["result"]["domains"]
        assert len(rows) == 1 and rows[0]["status"] == "Active", rows
        return rows[0]["instance_id"]

    seen = []

    def echo(label, generation):
        data = require(lab.echo(label), "completed")
        assert data["data"] == {"id": label, "role": "worker0", "generation": generation}
        seen.append((label, generation))

    until = time.monotonic() + 10
    while True:
        rows = api("inspect")["result"]["domains"]
        if rows and rows[0]["status"] == "Active":
            break
        if time.monotonic() >= until:
            raise RuntimeError("file-assembled worker did not activate")
        time.sleep(.05)
    initial = identity()
    echo("from-initial", "old")
    try:
        write("new")
        update = api("update")
        assert update["status"] == "completed", update
        new_id = identity()
        assert new_id > initial and update["result"]["instance_id"] == new_id, update
        echo("changed-file", "new")

        config.rename(config.with_suffix(".saved"))
        missing = api("update")
        assert missing["status"] == "execution_failed" and missing["result"]["error"] == "update_failed"
        assert "failed to read boot config" in missing["result"]["reason"], missing
        assert identity() == new_id
        echo("file-missing", "new")

        config.write_text("{ invalid", encoding="utf-8")
        corrupt = api("update")
        assert corrupt["status"] == "execution_failed" and corrupt["result"]["error"] == "update_failed"
        assert "failed to parse boot config" in corrupt["result"]["reason"], corrupt
        assert identity() == new_id
        echo("file-invalid", "new")

        write(None)
        no_domain = api("update")
        assert no_domain["status"] == "execution_failed" and no_domain["result"]["error"] == "update_failed"
        assert "unknown domain spec" in no_domain["result"]["reason"], no_domain
        assert identity() == new_id
        echo("entry-removed", "new")

        write("must-not-run", invalid_working_dir=True)
        invalid_spec = api("update")
        assert invalid_spec["status"] == "execution_failed" and invalid_spec["result"]["error"] == "update_failed", invalid_spec
        assert "working_dir" in invalid_spec["result"]["reason"], invalid_spec
        assert identity() == new_id
        echo("spec-invalid", "new")

        write("restored")
        assert api("update")["status"] == "completed"
        assert identity() > new_id
        echo("file-restored", "restored")
        assert [(r["id"], r["generation"]) for r in executions(lab.root)] == seen
    finally:
        api("stop")
    return {"file_reload_changed_generation": True, "failed_file_variants_unchanged": 4,
            "restored_file_update_succeeded": True, "successful_business_calls": len(seen)}
