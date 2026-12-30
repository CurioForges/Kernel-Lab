"""Compare indexed historical audit lookups before and after an isolated restart."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "large_audit_restart_lookup", "title": "Exact historical audit lookup across restart at explicitly selected tiers",
    "families": ["D12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py",
                "scenarios/terminal_delete_fixture.py", "scenarios/recovery_fixture.py"],
}
COLUMNS = "message_id,logical_id,seq,source_domain,target,message_type,policy,status,data,created_at"


def historical(n):
    src = n // 2
    status = "completed" if n % 2 == 0 else "execution_failed"
    body = json.dumps({"ordinal": n, "completion": status, "note": "history-fixture"}, sort_keys=True)
    return (f"history-message-{n:06d}", f"history-logical-{src:06d}", src + 1,
            "history_seed", f"worker{n % 2}.echo", "Echo", "durable", status, body, 1700000000000 + n)


def digest(rows):
    h = hashlib.sha256()
    count = 0
    for row in rows:
        h.update(json.dumps(row, separators=(",", ":")).encode() + b"\n")
        count += 1
    return count, h.hexdigest()


def run(lab):
    tier = os.environ.get("LAB_AUDIT_HISTORY_ROWS", "100000")
    allowed = {"100000", "1000000"} if sys.platform == "linux" else {"100000"}
    if tier not in allowed:
        raise ValueError(f"unsupported audit history tier for {sys.platform}: {tier}")
    rows = int(tier)
    lab.attach("worker0")
    # Preload only the isolated audit table; generated history is not execution evidence.
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.executemany(f"INSERT INTO audit ({COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (historical(i) for i in range(rows-1)))
    original = require(lab.echo("audit-history-positive"), "completed")
    ms = original["message_id"]
    real = query(lab.db, f"SELECT {COLUMNS} FROM audit WHERE message_id=?", (ms,))
    assert len(real) == 1
    real = real[0]
    assert real[4:8] == ("worker0.echo", "Echo", "durable", "completed")
    assert json.loads(real[8]) == original["data"] == {
        "id": "audit-history-positive", "role": "worker0", "generation": "old"}
    wanted = [historical(i) for i in (0, rows // 2, rows - 2)]
    fixture_digest = digest(historical(i) for i in range(rows-1))
    assert fixture_digest[0] == rows-1
    checks = {}

    def checkpoint(phase):
        assert query(lab.db, "SELECT COUNT(*) FROM audit") == [(rows,)]
        db = Path(lab.db).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(db, uri=True, timeout=5)) as conn:
            read = conn.execute(f"SELECT {COLUMNS} FROM audit WHERE source_domain=? ORDER BY id",
                                ("history_seed",))
            assert digest(read) == fixture_digest
        by_message, by_logical = [], []
        for row in [*wanted, real]:
            assert query(lab.db, f"SELECT {COLUMNS} FROM audit WHERE message_id=?", (row[0],)) == [row]
            children = query(lab.db, f"SELECT {COLUMNS} FROM audit WHERE logical_id=? ORDER BY message_id", (row[1],))
            if row == real:
                expected = [real]
            else:
                pos = (row[2]-1)*2
                expected = [historical(k) for k in (pos, pos+1) if k < rows-1]
            assert children == expected, (row[1], children, expected)
            by_message.append(row[0])
            by_logical.append({"logical_id": row[1], "children": len(children), "sha256": digest(children)[1]})
        ledger = snapshot(lab.db)
        assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"]
        assert ledger["live"] == ledger["outbox"] == 0
        checks[phase] = {"count": rows, "message_ids": by_message, "logical_groups": by_logical,
                         "fixture_count_and_sha256": fixture_digest}
    checkpoint("before")
    ending = abort_owned_kernel(lab, "restart with isolated large historical audit")
    lab.start()
    checkpoint("after")
    assert checks["before"] == checks["after"]
    lab.attach("worker0", generation="new")
    fresh = require(lab.echo("audit-history-recovery"), "completed")
    assert fresh["message_id"] != ms and fresh["data"]["generation"] == "new"
    assert query(lab.db, f"SELECT {COLUMNS} FROM audit WHERE message_id=?", (ms,)) == [real]
    assert query(lab.db, "SELECT COUNT(*) FROM audit") == [(rows+1,)]
    assert [(r["message_id"], r["generation"]) for r in executions(lab.root)] == [
        (ms, "old"), (fresh["message_id"], "new")]
    return {"lookups": checks, "termination": ending, "fresh_message_id": fresh["message_id"],
            "selected_audit_rows": rows, "seeded_rows": rows-1, "real_rows_before": 1, "post_restart_handler_entries": 1}
