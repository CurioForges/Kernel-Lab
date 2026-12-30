"""Independent read-only checks; no imports from the kernel or SDK."""
import collections
from contextlib import closing
import json
import sqlite3
from pathlib import Path


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def executions(root):
    return [row for path in sorted(root.glob("worker*-executions.jsonl")) for row in jsonl(path)]


def query(db, sql, args=()):
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as conn:
        return conn.execute(sql, args).fetchall()


def snapshot(db):
    return {"integrity": query(db, "PRAGMA integrity_check"),
            "audit": query(db, "SELECT status,count(*) FROM audit GROUP BY status"),
            "duplicate_terminal": query(db, "SELECT message_id,count(*) FROM audit GROUP BY message_id HAVING count(*)>1"),
            "live": query(db, "SELECT count(*) FROM messages")[0][0],
            "outbox": query(db, "SELECT count(*) FROM kernel_outbox")[0][0]}


def check_load(root, db, n):
    expected = {"load-" + str(i): "worker" + str(i % 2) for i in range(n)}
    seen = executions(root)
    receipts = jsonl(root / "driver-receipts.jsonl")
    assert collections.Counter(x["id"] for x in seen) == collections.Counter(expected.keys()), "execution identity/count mismatch"
    assert collections.Counter(x["id"] for x in receipts) == collections.Counter(expected.keys()), "receipt identity/count mismatch"
    ids = {x["id"]: x["message_id"] for x in seen}
    assert len(set(ids.values())) == n, "duplicate message ID"
    for x in seen:
        assert x["role"] == expected[x["id"]], "wrong route"
    for x in receipts:
        r = x.get("receipt", {})
        assert r.get("status") == "completed" and r.get("message_id") == ids[x["id"]], x
        assert r.get("data", {}).get("id") == x["id"] and r["data"]["role"] == expected[x["id"]], x
    audit = dict(query(db, "SELECT message_id,status FROM audit WHERE message_type='Echo'"))
    assert all(audit.get(mid) == "completed" for mid in ids.values()), "execution missing from durable audit"
    snap = snapshot(db)
    assert snap["integrity"] == [("ok",)] and not snap["duplicate_terminal"] and snap["live"] == 0 and snap["outbox"] == 0, snap
    return {"messages": n, "executions": len(seen), "receipts": len(receipts), "ledger": snap}
