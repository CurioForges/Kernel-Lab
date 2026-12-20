"""Check that schema diagnostics leave a disposable ledger logically unchanged."""
import json
import sqlite3
from contextlib import closing

from scenarios.common import require

CASE = {
    "id": "schema_diagnostics_no_repair",
    "title": "Offline check and refused startup preserve all existing ledger rows and schema",
    "families": ["A08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py"],
}


def dump(db):
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as cx:
        assert cx.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        return sorted(cx.iterdump())


def run(lab):
    lab.attach("worker0")
    seed = require(lab.echo("no-repair-seed", "store"), "completed")
    lab.close()
    source = dump(lab.db)
    assert any(seed["message_id"] in line for line in source)
    assert any("no-repair-seed" in line and 'INSERT INTO "store_worker0"' in line for line in source)
    worker = json.loads((lab.root / "worker0-old.json").read_bytes())
    counts = {}
    for label, drift in (("clean", False), ("drift", True)):
        db = lab.root / (label + ".db")
        with closing(sqlite3.connect(lab.db.as_uri() + "?mode=ro", uri=True)) as origin, closing(sqlite3.connect(db)) as target:
            origin.backup(target)
            if drift:
                target.execute("ALTER TABLE audit ADD COLUMN lab_drift TEXT DEFAULT 'must-retain'")
                target.commit()
        config = lab.root / (label + ".json")
        lab.save(config, {"db_path": str(db), "project_root": str(lab.root / (label + "-objects")),
                          "domains": [worker]})
        before = dump(db)
        assert (before == source) is not drift
        if drift:
            assert any("lab_drift" in line for line in before)
            assert any(seed["message_id"] in line and "must-retain" in line for line in before)
        lab.save(lab.root / (label + "-before.json"), before)
        rc, reply = lab.cli("--check", str(config), timeout=12)
        detail = reply.get("stdout", "") + reply.get("stderr", "")
        if drift:
            assert rc != 0 and "schema drift" in detail and "lab_drift" in detail, reply
        else:
            assert rc == 0 and "PASSED" in detail, reply
        after = dump(db)
        lab.save(lab.root / (label + "-after-check.json"), after)
        assert after == before
        if drift:
            rc, reply = lab.cli("--config", str(config), "--headless", timeout=12)
            detail = reply.get("stdout", "") + reply.get("stderr", "")
            assert rc != 0 and "SchemaDrift" in detail and "lab_drift" in detail, reply
            after = dump(db)
            lab.save(lab.root / (label + "-after-boot.json"), after)
            assert after == before
        counts[label] = len(before)
    assert dump(lab.db) == source
    return {"complete_logical_dump_lines": counts, "diagnostics_preserved_rows_and_schema": True}
