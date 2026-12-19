"""Compare the explicit checker and normal startup with isolated copies of real history."""
import json
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing

from oracles.ledger import query
from scenarios.common import require

CASE = {
    "id": "schema_and_history_checks", "title": "Checker detects drift and invalid audit; startup refuses core drift",
    "families": ["A08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0")
    saved = require(lab.echo("lab-saved-item", "store"), "completed")
    anchor = saved["message_id"]
    worker = json.loads((lab.root / "worker0-old.json").read_text(encoding="utf-8"))
    baseline = query(lab.db, "SELECT data FROM audit WHERE message_id=?", (anchor,))
    assert baseline and query(lab.db, "SELECT record_id FROM store_worker0") == [("lab-saved-item",)]

    def copy(label, sql=None, args=()):
        db = lab.root / (label + ".db")
        with closing(sqlite3.connect(lab.db)) as origin, closing(sqlite3.connect(db)) as target:
            origin.backup(target)
            if sql:
                target.execute(sql, args)
                target.commit()
        config = lab.root / (label + ".json")
        lab.save(config, {"db_path": str(db), "project_root": str(lab.root / (label + "-objects")),
                          "domains": [worker]})
        return db, config

    def check(config):
        rc, reply = lab.cli("--check", str(config), timeout=12)
        return rc, reply.get("stdout", "") + reply.get("stderr", "")

    clean_db, clean = copy("clean")
    steps = {}

    rc, text = check(clean)
    assert rc == 0 and "PASSED" in text, text
    assert query(clean_db, "SELECT data FROM audit WHERE message_id=?", (anchor,)) == baseline

    for table in ("audit", "store_worker0"):
        # Two fixed test identifiers, never derived from external input.
        db, config = copy("drift-" + table, f"ALTER TABLE {table} ADD COLUMN lab_drift TEXT")
        schema = query(db, f"PRAGMA table_info({table})")
        rows = query(db, f"SELECT * FROM {table}")
        rc, text = check(config)
        assert rc != 0 and f"::{table}" in text and "schema drift" in text and "lab_drift" in text, text
        assert query(db, f"PRAGMA table_info({table})") == schema
        assert query(db, f"SELECT * FROM {table}") == rows
        steps[table] = {"check_detected_drift": True}
        if table == "audit":
            rc, start = lab.cli("--config", str(config), "--headless", timeout=12)
            msg = start.get("stdout", "") + start.get("stderr", "")
            assert rc != 0 and "SchemaDrift" in msg and "lab_drift" in msg, start
            assert query(db, "PRAGMA table_info(audit)") == schema
            assert query(db, "SELECT * FROM audit") == rows
            steps[table]["runtime_refused_core_drift"] = True

    missing_db, missing = copy("missing-audit-data", "ALTER TABLE audit DROP COLUMN data")
    broken_schema = query(missing_db, "PRAGMA table_info(audit)")
    broken_rows = query(missing_db, "SELECT * FROM audit ORDER BY rowid")
    assert "data" not in {col[1] for col in broken_schema} and broken_rows
    rc, start = lab.cli("--config", str(missing), "--headless", timeout=12)
    reason = start.get("stdout", "") + start.get("stderr", "")
    assert rc != 0 and "SchemaDrift" in reason and "audit" in reason and "data" in reason, start
    assert query(missing_db, "PRAGMA table_info(audit)") == broken_schema
    assert query(missing_db, "SELECT * FROM audit ORDER BY rowid") == broken_rows
    assert query(clean_db, "SELECT data FROM audit WHERE message_id=?", (anchor,)) == baseline
    steps["audit_missing_data"] = {"runtime_refused_core_drift": True, "rows_and_schema_unchanged": True}

    historical, config = copy("history", "UPDATE audit SET data=? WHERE message_id=?", ("{ invalid", anchor))
    rc, text = check(config)
    assert rc != 0 and anchor in text and "ledger" in text.lower(), text
    assert query(historical, "SELECT data FROM audit WHERE message_id=?", (anchor,)) == [("{ invalid",)]
    # Ordinary zero-domain startup intentionally does not scan every historical record.
    pipe = "atl-history-" + uuid.uuid4().hex[:14]
    args = [str(lab.args.kernel), "--control-pipe", pipe, "--control-token", lab.token, "--db", str(historical),
            "--root", str(lab.root / "historical-objects"), "--headless"]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    with (lab.root / "history-start.log").open("ab") as stream:
        p = subprocess.Popen(args, cwd=lab.root, env=lab.env, stdout=stream, stderr=stream, **flags)
        try:
            until = time.monotonic() + 12
            while True:
                if p.poll() is not None:
                    raise AssertionError("runtime refused history when only historical audit payload was invalid")
                rc, hello = lab.cli("control", "ping", "--pipe", pipe, timeout=3)
                if rc == 0:
                    assert hello["data"]["pong"]
                    break
                if time.monotonic() >= until:
                    raise RuntimeError("historical zero-domain boot did not answer")
                time.sleep(.07)
            assert query(historical, "SELECT data FROM audit WHERE message_id=?", (anchor,)) == [("{ invalid",)]
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=8)
    assert query(lab.db, "SELECT data FROM audit WHERE message_id=?", (anchor,)) == baseline
    return {"positive_control": True, "drift_checks": steps, "invalid_history_checker_rejected": True,
            "runtime_startup_left_old_history_intact": True}
