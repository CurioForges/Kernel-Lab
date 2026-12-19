"""Compare Python SDK historical view with SQLite on both sides of real import."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from oracles.ledger import query
from scenarios.cases.log_history_byte_budget import eventually

CASE = {
    "id": "log_transfer_history_boundary",
    "title": "Public QueryLogs includes an event only after real journal import",
    "families": ["H05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_transfer_history_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_history_byte_budget.py", "scenarios/common.py"],
}
PREFIX = "lab-transfer-proof-"


def run(lab):
    path = lab.root / "log-transfer-spec.json"
    script = Path(__file__).resolve().parents[2] / "domains/python/log_transfer_history_probe.py"
    lab.save(path, {"domain_id": "logtransfer", "command": sys.executable,
                   "working_dir": str(lab.root), "args": [str(script), str(lab.root)],
                   "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(path))
    assert rc == 0, result
    lab.names.add("logtransfer")
    spool = Path(str(lab.db) + ".log-spool.sqlite")
    pattern = "%" + PREFIX + "pending%"
    source = query(spool, "SELECT source_id FROM log_spool_metadata")[0][0]

    def main():
        return query(lab.db, "SELECT id,message,source_domain,level FROM hub_logs "
                     "WHERE message LIKE ? ORDER BY id DESC", (PREFIX + "%",))

    def pending():
        return query(spool, "SELECT seq,record FROM pending_logs WHERE record LIKE ?", (pattern,))

    def cursor():
        return query(lab.db, "SELECT last_seq FROM kernel_log_import WHERE source_id=?", (source,))[0][0]

    def read(phase, expected):
        (lab.root / (phase + ".go")).touch(exist_ok=False)
        raw = lab.root / (phase + ".json")
        eventually(raw.is_file, phase + " public QueryLogs reply")
        result = json.loads(raw.read_bytes())
        assert [(r["id"], r["message"], r["source_domain"], r["level"]) for r in result["logs"]] == expected
        assert result["total"] == len(expected) and not result["has_more"]
        assert result["next_before_id"] is None

    baseline = eventually(main, "baseline imported before taking writer lock")
    assert len(baseline) == 1 and baseline[0][1:] == (PREFIX + "baseline", "logtransfer", "INFO")
    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            (lab.root / "emit.go").touch(exist_ok=False)
            (seq, raw), = eventually(pending, "pending marker committed to the independent journal")
            record = json.loads(raw)
            assert (record["message"], record["source_domain"], record["level"]) == (
                PREFIX + "pending", "logtransfer", "INFO")
            assert main() == baseline and cursor() < seq
            read("before", baseline)
            assert pending() == [(seq, raw)] and main() == baseline and cursor() < seq
            lab.save(lab.root / "transfer-before-sql.json",
                     {"main": baseline, "pending": [[seq, record]], "cursor": cursor()})
        finally:
            lock.execute("ROLLBACK")

    eventually(lambda: cursor() >= seq and not pending(), "cursor committed and spool marker cleared")
    final = main()
    assert len(final) == 2 and final[0][1:] == (PREFIX + "pending", "logtransfer", "INFO")
    assert final[1:] == baseline and final[0][0] > baseline[0][0]
    read("after", final)
    lab.save(lab.root / "transfer-after-sql.json", {"main": final, "pending": pending(), "cursor": cursor()})
    return {"baseline": 1, "after_import": 2, "marker_sequence": seq}
