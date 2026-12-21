"""Run exactly one public QueryLogs read over a fixed committed native history."""
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.log_history_byte_budget import eventually
from scenarios.common import require

CASE = {
    "id": "log_history_single_read",
    "title": "One public QueryLogs read over 2,003 committed logs",
    "families": ["H09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_history_rows_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/log_history_byte_budget.py"],
}


def run(lab):
    path = lab.root / "logsingle.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/log_history_rows_probe.py"
    lab.save(path, {"domain_id": "logsingle", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), "logsingle"], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    assert rc == 0, reply
    lab.names.add("logsingle")
    eventually(lambda: lab.ctl("handlers", "--target", "logsingle.query", "--json")[1]
               .get("data", {}).get("count") == 1, "public query fixture registered")
    assert require(lab.call("logsingle.emit", "Emit", {}), "completed")["data"] == {"emitted": 2003}

    def rows():
        return query(lab.db, "SELECT id,message FROM hub_logs WHERE source_domain=? AND message LIKE ? ORDER BY id DESC",
                     ("logsingle", "lab-row-boundary-%"))

    expected = eventually(lambda: (r if len(r := rows()) >= 2003 else None), "all logs committed")
    assert [m for _, m in expected] == [f"lab-row-boundary-{i:04d}" for i in reversed(range(2003))]
    ids = [i for i, _ in expected]
    assert len(set(ids)) == 2003
    lab.save(lab.root / "single-before.json", expected)
    result = require(lab.call("logsingle.query", "Query", {"limit": 2000}), "completed")
    page = result["data"]
    assert (page["status"], page["ids"], page["total"], page["more"], page["next"]) == (
        "completed", ids[:2000], 2000, True, ids[1999]), page
    lab.save(lab.root / "single-result.json", result)
    after = rows()
    assert after == expected
    lab.save(lab.root / "single-after.json", after)
    return {"committed_logs": len(ids), "query_logs_calls": 1, "returned": len(page["ids"])}
