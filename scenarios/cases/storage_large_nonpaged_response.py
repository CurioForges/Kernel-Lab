"""Verify a 12 MiB compact nonpaged result through the public SDK, not raw IPC."""
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time
from contextlib import closing

from oracles.ledger import query, snapshot

FIXTURE = "domains/python/storage_large_nonpaged_probe.py"
CASE = {
    "id": "storage_large_nonpaged_response", "title": "Twelve MiB of verified nonpaged storage response",
    "families": ["E03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", FIXTURE, "oracles/ledger.py"],
}
SIZE = 12 * 1024 * 1024
COUNT = 24


def compact(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def run(lab):
    role = "largequery"
    spec = lab.root / "largequery.json"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / FIXTURE)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"probe attach failed: {reply}")
    lab.names.add(role)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        rc, reply = lab.ctl("handlers", "--target", role + ".inspect", "--json")
        if not rc and reply.get("data", {}).get("count") == 1:
            break
        time.sleep(.05)
    else:
        raise RuntimeError("probe did not register")

    def inspect(action):
        rc, result = lab.call(role + ".inspect", "InspectStorage", {"action": action})
        assert rc == 0 and result["status"] == "completed", result
        data = result["data"]
        assert data["status"] == "completed" and data["count"] == COUNT
        assert data["keys"] == ["count", "domain", "items"]
        return data

    def physical():
        return query(lab.db, "SELECT record_id,category,created_at,message_id,data "
                             "FROM store_largequery ORDER BY created_at,record_id")

    small = inspect("prepare")
    seeded = physical()
    assert len(seeded) == COUNT
    want_ids = [r[0] for r in seeded]
    assert set(want_ids) == {f"row-{i:02d}" for i in range(COUNT)}
    assert all(r[1] == "fixed" and json.loads(r[4]) == {"text": ""} for r in seeded)
    model = copy.deepcopy(small["small_result"])
    assert model["domain"] == role and model["count"] == COUNT and small["record_ids"] == want_ids
    assert [r["record_id"] for r in model["items"]] == want_ids
    assert all(row["data"] == {"text": ""} for row in model["items"])
    small_bytes = compact(model)
    assert small["bytes"] == len(small_bytes) < 16384
    assert hashlib.sha256(small_bytes).hexdigest() == small["sha256"]

    share, extra = divmod(SIZE - len(small_bytes), COUNT)
    writes = []
    for i, row in enumerate(model["items"]):
        length = share + (i < extra)
        stamp = f"fixture-{row['record_id']}:{i:02d};"
        value = (stamp * (length // len(stamp) + 1))[:length]
        row["data"] = {"text": value}
        writes.append((json.dumps(row["data"]), row["record_id"]))
    expected_bytes = compact(model)
    assert len(expected_bytes) == SIZE
    digest = hashlib.sha256(expected_bytes).hexdigest()

    # Change only payloads in the synthetic isolated fixture; this is a read test,
    # not a claim about write throughput or oversized single-request input.
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.executemany("UPDATE store_largequery SET data=? WHERE record_id=?", writes)
    committed = physical()
    assert [r[:4] for r in committed] == [r[:4] for r in seeded]
    assert [json.loads(r[4]) for r in committed] == [r["data"] for r in model["items"]]
    actual = inspect("measure")
    assert actual["message_id"] != small["message_id"]
    assert actual["record_ids"] == want_ids and actual["bytes"] == SIZE and actual["sha256"] == digest
    assert physical() == committed
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"response_bytes": actual["bytes"], "response_sha256": digest, "rows": actual["count"],
            "small_response_bytes": small["bytes"], "small_response_sha256": small["sha256"],
            "canonical_json_measurement": True, "page": False}
