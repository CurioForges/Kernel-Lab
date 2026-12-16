"""Isolate the log row-count limit from the independent 2 MiB page limit."""
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.log_history_byte_budget import eventually
from scenarios.common import require

CASE = {
    "id": "log_history_row_limit", "title": "QueryLogs row-count boundaries and exclusive cursor",
    "families": ["H05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_history_rows_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/log_history_byte_budget.py",
                "domains/python/log_history_budget_probe.py"],
}
PREFIX = "lab-row-boundary-"
COUNT = 2003


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/log_history_rows_probe.py"
    path = lab.root / "logrows-spec.json"
    lab.save(path, {"domain_id": "logrows", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), "logrows"], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"row fixture failed to attach: {reply}")
    lab.names.add("logrows")
    eventually(lambda: lab.ctl("handlers", "--target", "logrows.emit", "--json")[1]
               .get("data", {}).get("count"), "row fixture registered")
    assert require(lab.call("logrows.emit", "Emit", {}), "completed")["data"] == {"emitted": COUNT}

    def db_rows():
        return query(lab.db, "SELECT id,message FROM hub_logs WHERE message LIKE ? ORDER BY id DESC", (PREFIX + "%",))

    eventually(lambda: len(db_rows()) >= COUNT, "independent ledger contains all short logs")
    rows = db_rows()
    assert [m for _, m in rows] == [f"{PREFIX}{i:04d}" for i in range(COUNT - 1, -1, -1)]
    original = [i for i, _ in rows]
    assert len(set(original)) == COUNT

    def history(limit, cursor=None):
        params = {"limit": limit}
        if cursor is not None:
            params["before_id"] = cursor
        return require(lab.call("logrows.query", "Query", params), "completed")["data"]

    checks = []
    for cursor in (None, original[0]):
        remaining = [i for i in original if cursor is None or i < cursor]
        zero = history(0, cursor)
        lab.save(lab.root / ("zero-limit-" + str(cursor) + ".json"), zero)
        assert zero["status"] == "contract_invalid", zero
        assert zero["error"]["error"] == "invalid_log_query", zero
        assert "limit" in str(zero["error"]), zero
        checks.append({"limit": 0, "cursor_supplied": cursor is not None, "error": zero["error"]["error"]})
        for limit in (1, 2000, 2001):
            page = history(limit, cursor)
            n = min(limit, 2000)
            assert page["status"] == "completed" and page["ids"] == remaining[:n], page
            assert page["total"] == n and page["more"] and page["next"] == remaining[n - 1], page
            assert page["page_bytes"] < 1024 * 1024, "row boundary confounded by response byte size"
            checks.append({"limit": limit, "cursor_supplied": cursor is not None, "rows": n,
                           "page_bytes": page["page_bytes"]})
            if n == 2000:
                tail = history(2001, page["next"])
                assert tail["status"] == "completed" and tail["ids"] == remaining[n:], tail
                assert tail["total"] == len(remaining) - n and not tail["more"] and tail["next"] is None, tail
    return {"checks": checks, "stored": COUNT, "cursor_excludes_boundary": True}
