"""Offline diagnostics for one missing column on an isolated domain-table copy."""
import json
import sqlite3
from contextlib import closing

from scenarios.cases.schema_diagnostics_no_repair import dump
from scenarios.common import require

CASE = {
    "id": "domain_check_missing_column",
    "title": "Offline checker identifies missing domain table column without rewriting the copy",
    "families": ["A08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py",
                "scenarios/cases/schema_diagnostics_no_repair.py"],
}


def run(lab):
    lab.attach("worker0")
    mid = require(lab.echo("domain-schema-seed", "store"), "completed")["message_id"]
    lab.close()
    original = dump(lab.db)
    worker = json.loads((lab.root / "worker0-old.json").read_bytes())
    counts = {}
    for label in ("domain-clean", "domain-missing"):
        db = lab.root / (label + ".db")
        with closing(sqlite3.connect(lab.db.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(db)) as copy:
            source.backup(copy)
            names = [r[1] for r in copy.execute("PRAGMA table_info(store_worker0)")]
            assert "data" in names, names
            if label == "domain-missing":
                copy.execute("ALTER TABLE store_worker0 DROP COLUMN data")
                copy.commit()
                assert [r[1] for r in copy.execute("PRAGMA table_info(store_worker0)")] == [s for s in names if s != "data"]
            assert copy.execute("SELECT record_id FROM store_worker0").fetchall() == [("domain-schema-seed",)]
            assert copy.execute("SELECT status FROM audit WHERE message_id=?", (mid,)).fetchall() == [("completed",)]
        config = lab.root / (label + ".json")
        lab.save(config, {"db_path": str(db), "project_root": str(lab.root / (label + "-objects")),
                          "domains": [worker]})
        before = dump(db)
        lab.save(lab.root / (label + "-before.json"), before)
        rc, result = lab.cli("--check", str(config), timeout=12)
        detail = result.get("stdout", "") + result.get("stderr", "")
        if label == "domain-clean":
            assert rc == 0 and "PASSED" in detail and before == original, result
        else:
            assert rc != 0 and "::store_worker0" in detail and "schema drift" in detail and "data" in detail, result
        after = dump(db)
        lab.save(lab.root / (label + "-after.json"), after)
        assert after == before
        counts[label] = len(before)
    assert dump(lab.db) == original
    return {"table": "store_worker0", "absent_column": "data", "offline_only": True,
            "complete_dump_counts": counts}
