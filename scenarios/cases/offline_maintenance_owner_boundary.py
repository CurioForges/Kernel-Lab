"""An offline index rebuilder cannot change an actively owned database."""
from contextlib import closing
import hashlib
import json
import sqlite3

from scenarios.cases.storage_index_rebuild_consistency import (
    DATA_INDEX, FIELD, PARAM_INDEX, ROLE, TABLE, matches, state, write,
)
from scenarios.storage_fixture import attach_storage

CASE = {
    "id": "offline_maintenance_owner_boundary",
    "title": "Offline maintenance leaves a running owner's rows and index state untouched",
    "families": ["A09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "scenarios/storage_fixture.py", "scenarios/cases/storage_index_rebuild_consistency.py"],
}


def storage_snapshot(lab):
    with closing(sqlite3.connect(lab.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        return {
            "ddl": db.execute("SELECT name,sql FROM sqlite_schema WHERE tbl_name=? ORDER BY name", (TABLE,)).fetchall(),
            "fields": db.execute("SELECT * FROM kernel_storage_index_fields WHERE table_name=? ORDER BY 1,2,3",
                                 (TABLE,)).fetchall(),
            "rows": db.execute(f"SELECT * FROM {TABLE} ORDER BY record_id").fetchall(),
        }


def digest(snapshot):
    return hashlib.sha256(json.dumps(snapshot, separators=(",", ":")).encode()).hexdigest()


def run(lab):
    attach_storage(lab, ROLE)
    write(lab, "from-data", {FIELD: "match"})
    write(lab, "from-params", {"marker": "params-only"}, **{FIELD: "match"})
    write(lab, "different", {FIELD: "different"})
    expected = {"from-data": {FIELD: "match"}, "from-params": {"marker": "params-only"}}
    assert matches(lab, "match") == expected
    assert state(lab) == ({"data", "params"}, set()), "fixture must have real pending index work"
    config = lab.root / "offline-maintenance-owner.json"
    lab.save(config, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": []})
    owner = lab.p
    assert owner.poll() is None
    before = storage_snapshot(lab)
    args = ("--config", str(config), "--rebuild-storage-indexes")
    denied, detail = lab.cli(*args, timeout=10)
    after_denied = storage_snapshot(lab)
    evidence = {"rebuild_while_owned_exit": denied, "same_running_owner": lab.p is owner and owner.poll() is None,
                "before": digest(before), "after_denial": digest(after_denied)}
    lab.save(lab.root / "maintenance-boundary.json", evidence)
    assert denied > 0 and "cannot acquire exclusive kernel database owner" in json.dumps(detail), detail
    assert evidence["same_running_owner"] and lab.ctl("ping")[0] == 0
    assert after_denied == before
    assert matches(lab, "match") == expected and matches(lab, "missing") == {}
    lab.close()
    assert owner.poll() is not None
    ok, detail = lab.cli(*args, timeout=20)
    assert ok == 0, detail
    assert state(lab) == ({"data", "params"}, {DATA_INDEX, PARAM_INDEX})
    rebuilt = storage_snapshot(lab)
    assert before["rows"] == rebuilt["rows"] and rebuilt["ddl"] != before["ddl"]
    lab.start()
    attach_storage(lab, ROLE)
    assert matches(lab, "match") == expected and matches(lab, "different") == {"different": {FIELD: "different"}}
    assert matches(lab, "missing") == {}
    evidence.update(rebuild_after_exit=ok, indexes_built=2, rows_preserved=len(rebuilt["rows"]),
                    rebuilt=digest(rebuilt), exact_queries_verified=True)
    lab.save(lab.root / "maintenance-boundary.json", evidence)
    return evidence
