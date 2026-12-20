"""Witness an actual main-history INSERT failure and log journal recovery."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.log_spool_import_cutpoints import eventually
from scenarios.common import require

CASE = {
    "id": "log_spool_main_insert_retry",
    "title": "A rejected main history insert retries exactly once from the committed log spool",
    "families": ["H03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_spool_fault_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_spool_import_cutpoints.py", "scenarios/common.py"],
}
MESSAGE = "lab-spool-fault-cursor"
MARKER = "lab_main_history_insert_abort"


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/log_spool_fault_probe.py"
    spec = lab.root / "logfault.json"
    lab.save(spec, {"domain_id": "logfault", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script)], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("logfault")
    eventually(lambda: lab.ctl("handlers", "--target", "logfault.emit", "--json")[1]
               .get("data", {}).get("count") == 1, "logfault registered")
    spool = Path(str(lab.db) + ".log-spool.sqlite")
    (source,), = query(spool, "SELECT source_id FROM log_spool_metadata")

    def snapshot():
        return {
            "pending": query(spool, "SELECT seq,record FROM pending_logs WHERE record LIKE ?",
                             ('%"' + MESSAGE + '"%',)),
            "history": query(lab.db, "SELECT id,message,source_domain,level FROM hub_logs WHERE message=?",
                             (MESSAGE,)),
            "cursor": query(lab.db, "SELECT last_seq FROM kernel_log_import WHERE source_id=?", (source,)),
        }

    assert not snapshot()["history"] and not snapshot()["pending"]
    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as conn:
        conn.execute("""CREATE TRIGGER lab_main_history_insert_abort BEFORE INSERT ON hub_logs
                        WHEN NEW.message='lab-spool-fault-cursor'
                        BEGIN SELECT RAISE(ABORT,'lab_main_history_insert_abort'); END""")
        try:
            emitted = require(lab.call("logfault.emit", "Emit", {"point": "cursor"}), "completed")
            assert emitted["data"] == {"point": "cursor"}
            eventually(lambda: MARKER in (lab.root / "kernel.log").read_text(encoding="utf-8", errors="replace"),
                       "main INSERT fault reported")
            blocked = snapshot()
            (seq, raw), = blocked["pending"]
            row = json.loads(raw)
            assert (row["message"], row["source_domain"], row["level"]) == (MESSAGE, "logfault", "INFO")
            assert not blocked["history"] and all(value < seq for value, in blocked["cursor"])
            lab.save(lab.root / "blocked-main-insert.json", {"source": source, "message_id": emitted["message_id"],
                                                            "state": blocked})
        finally:
            conn.execute("DROP TRIGGER lab_main_history_insert_abort")

    def drained():
        state = snapshot()
        return state if not state["pending"] and any(x >= seq for x, in state["cursor"]) else None

    state = eventually(drained, "cursor advanced and spool released after retry")
    (_id, *fields), = state["history"]
    assert fields == [MESSAGE, "logfault", "INFO"]
    assert query(lab.db, "PRAGMA integrity_check") == query(spool, "PRAGMA integrity_check") == [("ok",)]
    lab.save(lab.root / "recovered-main-insert.json", state)
    return {"blocked_seq": seq, "main_rows_before_retry": 0, "main_rows_after_retry": 1}
