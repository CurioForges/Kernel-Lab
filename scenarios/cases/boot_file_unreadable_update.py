"""A config path that cannot be read as a file cannot evict a healthy domain."""
import subprocess
import sys
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "boot_file_unreadable_update", "title": "Unreadable boot file preserves the serving generation",
    "families": ["J05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/boot_update_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    lab.close()
    fixture = Path(__file__).resolve().parents[2] / "domains/python"
    config = lab.root / "assembly.json"
    parked = lab.root / "assembly.saved"
    trace = lab.root / "unreadable-update.json"

    def spec(name, script, *args):
        return {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                "args": [str(fixture / script), *args], "env": {"PYTHONPATH": str(lab.sdk)},
                "auto_restart": False}

    def write(generation):
        lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"),
                          "domains": [spec("manager", "boot_update_probe.py"),
                                      spec("worker0", "probe.py", "worker0", generation, str(lab.root))]})

    write("original")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    with (lab.root / "kernel-config.log").open("ab") as log:
        lab.p = subprocess.Popen([str(lab.args.kernel), "--config", str(config), "--headless"],
                                 cwd=lab.root, env=lab.env, stdout=log, stderr=log, **flags)

    def api(operation, allow_starting=False):
        result = lab.call("manager.exercise", "Exercise", {"operation": operation})
        if allow_starting and result[0] != 0:
            return None
        return require(result, "completed")["data"]

    def active(allow_starting=False):
        report = api("inspect", allow_starting)
        if report is None:
            return None
        doms = report["result"]["domains"]
        if doms and doms[0]["status"] == "Active":
            assert len(doms) == 1 and doms[0]["domain_id"] == "worker0", report
            return doms[0]["instance_id"]
        return None

    calls = {}

    def echo(label, generation):
        receipt = require(lab.echo(label), "completed")
        assert receipt["data"] == {"id": label, "role": "worker0", "generation": generation}, receipt
        calls[label] = receipt["message_id"]
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (receipt["message_id"],)) == [
            ("worker0.echo", "completed")]

    initial = wait_for(lambda: active(True), "file-assembled generation active")
    echo("before-unreadable", "original")
    config.rename(parked)
    config.mkdir()
    try:
        assert config.is_dir() and parked.is_file()
        try:
            config.read_bytes()
        except OSError as observed:
            read_error = {"type": type(observed).__name__, "errno": observed.errno}
        else:
            raise AssertionError("the replacement was unexpectedly readable as a config file")
        rejected = api("update")
        assert rejected["status"] == "execution_failed" and rejected["result"]["error"] == "update_failed", rejected
        assert "failed to read boot config" in rejected["result"]["reason"], rejected
        retained = active()
        assert retained == initial and config.is_dir()
        echo("after-unreadable", "original")
    finally:
        config.rmdir()
        parked.rename(config)

    write("restored")
    update = api("update")
    assert update["status"] == "completed", update
    recovered = active()
    assert recovered == update["result"]["instance_id"] and recovered > initial, update
    echo("after-valid-reload", "restored")
    old, kept, new = executions(lab.root)
    assert [(r["id"], r["message_id"], r["generation"]) for r in (old, kept, new)] == [
        (label, mid, "restored" if label == "after-valid-reload" else "original") for label, mid in calls.items()]
    assert api("stop")["status"] == "completed"
    lab.save(trace, {"read_error": read_error, "rejected": rejected, "initial": initial, "retained": retained,
                     "recovered": recovered, "calls": calls})
    return {"unreadable_path_rejected": True, "original_route_preserved": True, "valid_reload_succeeded": True}
