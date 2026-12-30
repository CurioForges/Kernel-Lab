"""Sample an ordinary QueryLogs read repeatedly over a fixed native history."""
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.log_history_byte_budget import eventually
from scenarios.common import require

CASE = {
    "id": "log_history_stable_reads",
    "title": "Stable QueryLogs view over 2,003 committed ordinary logs",
    "families": ["H09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_history_rows_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_history_byte_budget.py", "scenarios/common.py"],
}
PREFIX = "lab-row-boundary-"
COUNT = 2003


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/log_history_rows_probe.py"
    spec = lab.root / "logstable.json"
    lab.save(spec, {"domain_id": "logstable", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), "logstable"], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, result
    lab.names.add("logstable")
    eventually(lambda: lab.ctl("handlers", "--target", "logstable.query", "--json")[1]
               .get("data", {}).get("count") == 1, "public query fixture registered")
    assert require(lab.call("logstable.emit", "Emit", {}), "completed")["data"] == {"emitted": COUNT}

    def rows():
        return query(lab.db, "SELECT id,message FROM hub_logs WHERE source_domain=? "
                             "AND message LIKE ? ORDER BY id DESC", ("logstable", PREFIX + "%"))

    expected = eventually(lambda: (r if len(r := rows()) >= COUNT else None), "all logs imported")
    assert [m for _, m in expected] == [f"{PREFIX}{i:04d}" for i in reversed(range(COUNT))]
    lab.save(lab.root / "logstable-before.json", expected)
    ids = [n for n, _ in expected]
    assert len(set(ids)) == COUNT
    samples = []
    # A single bounded control plus four identical explicit reads of the same immutable view.
    for label, limit in [("control", 1)] + [(f"repeat{i}", 2000) for i in range(4)]:
        result = require(lab.call("logstable.query", "Query", {"limit": limit}), "completed")
        page = result["data"]
        assert page["status"] == "completed" and page["ids"] == ids[:limit], result
        assert page["total"] == limit and page["more"] is True and page["next"] == ids[limit - 1], page
        lab.save(lab.root / f"logstable-{label}.json", result)
        samples.append(result)
    assert len({r["message_id"] for r in samples}) == len(samples)
    assert all(r["data"] == samples[1]["data"] for r in samples[1:])
    final = rows()
    assert final == expected
    lab.save(lab.root / "logstable-after.json", final)
    return {"committed_logs": COUNT, "standalone_control": 1, "repeated_reads": 4, "rows_per_repeat": 2000}
