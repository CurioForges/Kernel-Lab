"""Explicit empty file assembly uses the configured isolated database and root."""
import hashlib
import json
import subprocess
import sys
import time
from scenarios.common import require
from oracles.ledger import query, snapshot

CASE = {
    "id": "config_empty_boot_health", "title": "Empty config boot, public runtime health and empty business registry",
    "families": ["A01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.close()
    lab.db = lab.root / "config-empty.db"
    root = lab.root / "config-objects"
    config = lab.root / "explicit-empty.json"
    assert not lab.db.exists() and not root.exists()
    root.mkdir()
    marker = root / "preexisting-marker"
    marker.write_bytes(b"isolated config root marker\n")
    before = marker.stat().st_mtime_ns
    expected = hashlib.sha256(marker.read_bytes()).hexdigest()
    lab.save(config, {"db_path": str(lab.db), "project_root": str(root), "domains": []})
    argv = [str(lab.args.kernel), "--config", str(config), "--headless"]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    with (lab.root / "config-boot.log").open("wb") as log:
        lab.p = subprocess.Popen(argv, cwd=lab.root, env=lab.env, stdout=log, stderr=log, **flags)
    def read(target, kind, params):
        return lab.cli("call", target, json.dumps({"message_type": kind, "params": params, "data": {}}),
                       "--config", str(config), "--envelope", timeout=5)
    deadline = time.monotonic() + 15
    while True:
        assert lab.p.poll() is None, "empty config host exited"
        rc, reply = read("kernel.runtime", "QueryRuntime", {})
        if rc == 0:
            health = require((rc, reply), "completed")
            break
        assert time.monotonic() < deadline, "empty config runtime not reachable"
        time.sleep(.05)
    registry = require(read("kernel.registry", "QueryHandlers", {"scope":"business", "view":"directory"}), "completed")
    assert health["data"]["count"] == 0 and health["data"]["domains"] == [] and health["data"]["domain"] is None
    assert registry["data"]["count"] == 0 and registry["data"]["routes"] == [] and registry["data"]["handlers"] == []
    assert lab.p.poll() is None and root.is_dir() and root.resolve().parent == lab.root.resolve()
    assert marker.stat().st_mtime_ns == before and hashlib.sha256(marker.read_bytes()).hexdigest() == expected
    assert query(lab.db, "SELECT owner,virtual_path FROM objects") == []
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
    proof = {"config":json.loads(config.read_bytes()), "launch_flags":argv[1:], "health":health,
             "registry":registry, "actual_control_ping":False, "root_at_health":root.is_dir(),
             "root_marker_sha256":expected, "marker_unchanged":True, "snapshot":snap}
    lab.save(lab.root / "config-boot-proof.json", proof)
    return {"entry":"config_zero_domains", "healthy_public_query":True, "business_routes":0,
            "precreated_root_preserved":True, "actual_control_ping":False}
