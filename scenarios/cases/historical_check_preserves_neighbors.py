"""Historical checker preserves both intact and malformed history on disposable copies."""
import json
import sqlite3
from contextlib import closing

from scenarios.common import require

CASE = {"id": "historical_check_preserves_neighbors", "title": "Historical diagnostic preserves healthy neighbors and malformed row",
        "families": ["D11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py"]}


def dump(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cx:
        return list(cx.iterdump())


def audit(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cx:
        return cx.execute("SELECT * FROM audit ORDER BY message_id").fetchall(), [x[1] for x in cx.execute("PRAGMA table_info(audit)")]


def run(lab):
    lab.attach("worker0")
    replies = [require(lab.echo(label, "store"), "completed") for label in ("neighbor-before", "damaged-history", "neighbor-after")]
    ids = [r["message_id"] for r in replies]
    assert len(set(ids)) == 3
    clean = lab.root / "healthy-copy.db"
    bad = lab.root / "history-copy.db"
    with closing(sqlite3.connect(lab.db)) as origin, closing(sqlite3.connect(clean)) as target:
        origin.backup(target)
    with closing(sqlite3.connect(clean)) as origin, closing(sqlite3.connect(bad)) as target:
        origin.backup(target)
        assert target.execute("UPDATE audit SET data=? WHERE message_id=?", ("{ invalid", ids[1])).rowcount == 1
        target.commit()
    healthy_rows, columns = audit(clean)
    malformed_rows, bad_columns = audit(bad)
    assert columns == bad_columns
    indexed = {row[columns.index("message_id")]: row for row in healthy_rows}
    assert set(ids) <= indexed.keys()
    for reply in replies:
        row = indexed[reply["message_id"]]
        assert row[columns.index("status")] == "completed"
        assert json.loads(row[columns.index("data")]) == reply["data"]
    idx = columns.index("data")
    expected = [tuple("{ invalid" if i == idx and row[columns.index("message_id")] == ids[1] else v
                      for i, v in enumerate(row)) for row in healthy_rows]
    assert malformed_rows == expected
    worker = json.loads((lab.root / "worker0-old.json").read_text(encoding="utf-8"))
    for name, db, accepted in (("healthy", clean, True), ("malformed", bad, False)):
        config = lab.root / (name + ".json")
        lab.save(config, {"db_path": str(db), "project_root": str(lab.root / (name + "-objects")), "domains": [worker]})
        before = dump(db)
        lab.save(lab.root / (name + "-before.json"), before)
        rc, result = lab.cli("--check", str(config), timeout=12)
        text = result.get("stdout", "") + result.get("stderr", "")
        if accepted:
            assert rc == 0 and "PASSED" in text, text
        else:
            assert rc != 0 and ids[1] in text and "invalid status or JSON payload" in text, text
        after = dump(db)
        lab.save(lab.root / (name + "-after.json"), after)
        assert after == before
    assert audit(clean)[0] == healthy_rows and audit(bad)[0] == malformed_rows
    lab.save(lab.root / "historical-neighbors-proof.json", {"ids": ids, "columns": columns, "healthy": healthy_rows, "malformed": malformed_rows})
    return {"healthy_neighbors": 2, "malformed_rows": 1, "clean_checker_passed": True, "malformed_checker_refused": True, "both_logical_dumps_unchanged": True}
