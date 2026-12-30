"""Observe committed intermediate cursor positions while an isolated log backlog drains."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time

from oracles.ledger import query
from scenarios.cases.log_spool_locked_database import COUNT, PREFIX, wait_for
from scenarios.cases.main_writer_lock_control import competing_writer

CASE = {
    "id": "log_import_cursor_progress", "title": "Independent cursor checkpoints during actual log import",
    "families": ["E08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_spool_load_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_spool_locked_database.py", "scenarios/cases/main_writer_lock_control.py"],
}


def run(lab):
    path = lab.root / "logload-spec.json"
    lab.save(path, {"domain_id": "logload", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/log_spool_load_probe.py"),
                             str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add("logload")
    wait_for((lab.root / "generator-ready").exists, "emitter initialized", 10)
    spool = Path(str(lab.db) + ".log-spool.sqlite")
    source, = query(spool, "SELECT source_id FROM log_spool_metadata")[0]
    pattern = f"%{PREFIX}%"
    wanted = [(f"{PREFIX}{i:05d}", "logload", "INFO") for i in range(COUNT)]

    def accepted():
        rows = query(spool, "SELECT seq,record FROM pending_logs WHERE record LIKE ? ORDER BY seq", (pattern,))
        return rows if len(rows) >= COUNT else None

    db = Path(lab.db).resolve().as_uri() + "?mode=ro"
    cursor_sql = "SELECT coalesce((SELECT last_seq FROM kernel_log_import WHERE source_id=?),0)"
    with closing(sqlite3.connect(db, uri=True, timeout=5)) as reader, closing(
            sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            (lab.root / "begin-bounded-emission").touch(exist_ok=False)
            rows = wait_for(accepted, "whole fixed log range in journal", 180)
            actual = [(r["message"], r["source_domain"], r["level"]) for _, raw in rows
                      for r in [json.loads(raw)]]
            assert actual == wanted
            assert (lab.root / "emission-returned").is_file()
            first, last = rows[0][0], rows[-1][0]
            assert competing_writer(lab.db, True) == "SQLITE_BUSY"
            before, = reader.execute(cursor_sql, (source,)).fetchone()
            assert before < first
            assert query(lab.db, "SELECT count(*) FROM hub_logs WHERE message LIKE ?", (PREFIX + "%",)) == [(0,)]
        finally:
            lock.execute("ROLLBACK")
        unlocked = time.monotonic_ns()
        samples = []
        prior = before
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            pos, = reader.execute(cursor_sql, (source,)).fetchone()
            ns = time.monotonic_ns()
            assert pos >= prior
            if pos != prior:
                samples.append({"seq": pos, "observed_ns": ns})
                prior = pos
            if pos >= last:
                break
            time.sleep(.001)
        assert prior >= last, "import cursor did not cross accepted watermark"
    if not any(first <= s["seq"] < last for s in samples):
        raise RuntimeError("independent reader missed every intermediate commit; no active-import sample")
    wait_for(lambda: query(spool, "SELECT count(*) FROM pending_logs WHERE record LIKE ?", (pattern,)) == [(0,)],
             "accepted range removed after import", 15)
    assert query(lab.db, "SELECT message,source_domain,level FROM hub_logs WHERE message LIKE ? ORDER BY id",
                 (PREFIX + "%",)) == wanted
    return {"accepted": len(rows), "first_seq": first, "last_seq": last, "cursor_before_unlock": before,
            "unlock_returned_ns": unlocked, "cursor_samples": samples, "exact_main_rows": len(wanted),
            "accepted_range_drained": True}
