"""Verify a logical row limit is reduced by the real page byte budget, not truncation."""
import hashlib
import sys
import time
from pathlib import Path

from oracles.ledger import query
from scenarios.common import require

CASE = {
    "id": "log_history_byte_budget", "title": "Log history pages by bytes and explicitly rejects an oversized first row",
    "families": ["H05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_history_budget_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}
PREFIX = "lab-log-budget-"


def eventually(probe, label):
    end = time.monotonic() + 20
    while time.monotonic() < end:
        found = probe()
        if found:
            return found
        time.sleep(.05)
    raise RuntimeError("fixture checkpoint not reached: " + label)


def run(lab):
    path = lab.root / "budget-spec.json"
    lab.save(path, {"domain_id": "logbudget", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/log_history_budget_probe.py"),
                             "logbudget"], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"budget fixture failed to attach: {reply}")
    lab.names.add("logbudget")
    eventually(lambda: lab.ctl("handlers", "--target", "logbudget.emit", "--json")[1]
               .get("data", {}).get("count"), "logbudget service")
    assert require(lab.call("logbudget.emit", "Emit", {}), "completed")["data"] == {"written_to_sdk": 4}

    def all_rows():
        rows = query(lab.db, "SELECT id,message FROM hub_logs WHERE message LIKE ? ORDER BY id DESC",
                     (PREFIX + "%",))
        return rows if len(rows) >= 4 else None

    stored = eventually(all_rows, "four full-sized records persisted independently")
    large_id, large = stored[0]
    assert large == PREFIX + "single:" + "z" * (2 * 1024 * 1024)
    expected_rows = []
    for i, (row_id, message) in zip((2, 1, 0), stored[1:], strict=True):
        expected = PREFIX + f"page-{i}:" + chr(97 + i) * (750 * 1024)
        assert message == expected, (row_id, len(message))
        expected_rows.append({"id": row_id, "length": len(expected.encode()),
                              "sha256": hashlib.sha256(expected.encode()).hexdigest()})

    def read(**params):
        return require(lab.call("logbudget.query", "Query", params), "completed")["data"]

    first = read(suffix="page-")
    assert first == {"status": "completed", "more": True, "next": expected_rows[1]["id"], "rows": expected_rows[:2]}, first
    second = read(suffix="page-", before_id=first["next"])
    assert second == {"status": "completed", "more": False, "next": None, "rows": expected_rows[2:]}, second
    failure = read(suffix="")
    assert failure["status"] == "execution_failed" and failure["data"]["error"] == "query_logs_failed", failure
    reason = failure["data"]["reason"]
    assert f"id={large_id}" in reason and "2097152 byte history page budget" in reason, failure
    assert read(suffix="page-") == first, "oversized row broke subsequent scoped queries"
    return {"byte_budget": 2 * 1024 * 1024, "rows_per_page": [2, 1],
            "unfiltered_largest_record_reported": large_id, "scoped_query_still_matches": True}
