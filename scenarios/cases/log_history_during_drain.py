"""Read the released log spool via the ordinary public SDK history query."""
import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from oracles.ledger import query
from scenarios.common import require

CASE = {
    "id": "log_history_during_drain", "title": "Public SDK history reads the unlocked log import during drain",
    "families": ["H02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_spool_load_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}
PREFIX = "lab-lock-record-"
COUNT = 12500


def wait_for(probe, label, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(.08)
    raise RuntimeError("required test cutpoint not reached: " + label)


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
    wait_for((lab.root / "generator-ready").exists, "SDK started before acquiring main writer lock", 10)
    spool = Path(str(lab.db) + ".log-spool.sqlite")
    expected = [(f"{PREFIX}{index:05d}", "logload", "INFO") for index in range(COUNT)]
    source_id = query(spool, "SELECT source_id FROM log_spool_metadata")[0][0]

    def imported():
        return query(lab.db, "SELECT message,source_domain,level FROM hub_logs WHERE message LIKE ? ORDER BY id",
                     (PREFIX + "%",))

    def accepted_rows():
        return query(spool, "SELECT seq,record FROM pending_logs WHERE record LIKE ? ORDER BY seq", (f"%{PREFIX}%",))

    def journal_count():
        n = query(spool, "SELECT count(*) FROM pending_logs WHERE record LIKE ?", (f"%{PREFIX}%",))[0][0]
        return accepted_rows() if n >= COUNT else None

    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            # A second independent SQLite writer must fail; read-only inspection remains available.
            with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=0)) as contender:
                try:
                    contender.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as exc:
                    assert exc.sqlite_errorcode == sqlite3.SQLITE_BUSY, exc
                else:
                    raise AssertionError("main writer lock was not established")
            before = time.monotonic()
            (lab.root / "begin-bounded-emission").touch(exist_ok=False)
            # The full-sync WAL path is storage dependent. Keep a single 180s
            # deadline for this bounded 12,500-record run, not a throughput assertion.
            wait_for((lab.root / "emission-returned").exists, "all SDK emits returned under the lock", 175)
            rows = wait_for(journal_count, "durable independent log append under main writer lock",
                            max(0, 180 - (time.monotonic() - before)))
            actual = [json.loads(encoded) for _, encoded in rows]
            assert [(r["message"], r["source_domain"], r["level"]) for r in actual] == expected
            assert not imported(), "records appeared in main history before releasing writer lock"
            end_seq = rows[-1][0]
            assert query(spool, "PRAGMA journal_mode") == [("wal",)]
            locked_seconds = time.monotonic() - before
            # Retain the independent SQLite reader's exact committed rows for
            # comparison with the final history and SDK readback, not just a count.
            lab.save(lab.root / "locked-journal-rows.json", rows)
            lab.save(lab.root / "locked-journal-checkpoint.json",
                     {"verified_commit_count": len(actual), "before_unlock_history_count": 0,
                      "first_seq": rows[0][0], "last_seq": end_seq, "elapsed_seconds": locked_seconds,
                      "source_id": source_id, "other_writer_error": sqlite3.SQLITE_BUSY,
                      "journal_mode": "wal"})
        finally:
            lock.execute("ROLLBACK")

    def drained():
        cursor = query(lab.db, "SELECT last_seq FROM kernel_log_import WHERE source_id=?", (source_id,))
        return bool(cursor and cursor[0][0] >= end_seq) and not accepted_rows()

    samples = []
    cursor_sql = "SELECT coalesce((SELECT last_seq FROM kernel_log_import WHERE source_id=?),0)"
    count_sql = "SELECT count(*) FROM hub_logs WHERE message LIKE ?"
    def checkpoint():
        with closing(sqlite3.connect(lab.db.resolve().as_uri()+"?mode=ro", uri=True, isolation_level=None)) as reader:
            reader.execute("BEGIN")
            seq, = reader.execute(cursor_sql, (source_id,)).fetchone()
            count, = reader.execute(count_sql, (PREFIX + "%",)).fetchone()
            reader.execute("ROLLBACK")
            return [seq, count]

    for _ in range(20):
        begin = checkpoint()
        reply = require(lab.call("logload.history", "History", {}), "completed")
        end = checkpoint()
        page_rows = reply["data"]["logs"]
        suffixes = [int(r["message"].removeprefix(PREFIX)) for r in page_rows]
        assert all(r["source_domain"] == "logload" and r["level"] == "INFO" for r in page_rows)
        assert suffixes == sorted(set(suffixes), reverse=True)
        if suffixes:
            assert suffixes[0] < end[1]
        samples.append({"before": begin, "after": end,
                        "message_id": reply["message_id"], "max_record": suffixes[0] if suffixes else None,
                        "rows": len(suffixes)})
        if end[0] >= end_seq:
            break
    lab.save(lab.root / "drain-reads.json", samples)
    # A partial page proves the public response was based on intermediate committed history.
    assert any(0 < s["max_record"] + 1 < COUNT for s in samples if s["max_record"] is not None), samples
    wait_for(drained, "main cursor reached locked sequence range and pending journal cleared it", 40)
    assert imported() == expected, "main historical rows differ from the independently accepted journal"
    found = []
    cursor = None
    for _ in range(20):
        page = require(lab.call("logload.history", "History", {} if cursor is None else {"before_id": cursor}),
                       "completed")["data"]
        ids = [r["id"] for r in page["logs"]]
        assert ids and ids == sorted(set(ids), reverse=True)
        assert cursor is None or all(row_id < cursor for row_id in ids)
        found.extend((r["message"], r["source_domain"], r["level"]) for r in page["logs"])
        if not page["has_more"]:
            assert page["next_before_id"] is None
            break
        cursor = page["next_before_id"]
        assert cursor == ids[-1], page["next_before_id"]
    assert found == expected[::-1], "SDK historical view missing, duplicated or reordered rows"
    assert query(lab.db, "PRAGMA integrity_check") == [("ok",)]
    assert query(spool, "PRAGMA integrity_check") == [("ok",)]
    return {"locked_seconds": locked_seconds, "accepted_to_independent_wal": len(rows),
            "visible_under_lock_in_main_history": 0, "sdk_readback": len(found),
            "drained_verified_by_cursor_and_journal": True, "read_samples": len(samples)}
