"""Two statement-abort cutpoints on the log import path; not crash/fsync coverage."""
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from oracles.ledger import query
from scenarios.common import require

CASE = {
    "id": "log_spool_import_cutpoints", "title": "Log journal cursor-write and post-commit cleanup faults",
    "families": ["H03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_spool_fault_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}


def eventually(probe, label):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(.04)
    raise RuntimeError("required fault checkpoint not reached: " + label)


def run(lab):
    config = lab.root / "logfault.json"
    lab.save(config, {"domain_id": "logfault", "command": sys.executable, "working_dir": str(lab.root),
                      "args": [str(Path(__file__).resolve().parents[2] / "domains/python/log_spool_fault_probe.py")],
                      "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(config))
    if rc:
        raise RuntimeError(f"fault witness attach failed: {result}")
    lab.names.add("logfault")
    eventually(lambda: lab.ctl("handlers", "--target", "logfault.emit", "--json")[1]
               .get("data", {}).get("count"), "logfault.emit")
    spool = Path(str(lab.db) + ".log-spool.sqlite")
    source_id = query(spool, "SELECT source_id FROM log_spool_metadata")[0][0]

    def cursor():
        rows = query(lab.db, "SELECT last_seq FROM kernel_log_import WHERE source_id=?", (source_id,))
        return rows[0][0] if rows else 0

    def pending(message):
        return query(spool, "SELECT seq FROM pending_logs WHERE record LIKE ?", (f'%"{message}"%',))

    def historical(message):
        return query(lab.db, "SELECT message,source_domain,level FROM hub_logs WHERE message=?", (message,))

    log = lab.root / "kernel.log"
    checks = {}
    fixtures = (
        ("cursor", lab.db, "BEFORE INSERT ON kernel_log_import",
         "EXISTS(SELECT 1 FROM hub_logs WHERE message='lab-spool-fault-cursor')"),
        ("cleanup", spool, "BEFORE DELETE ON pending_logs",
         """OLD.record LIKE '%"lab-spool-fault-cleanup"%'"""),
    )
    for point, db, trigger_target, predicate in fixtures:
        marker = "lab_import_" + point + "_abort"
        message = "lab-spool-fault-" + point
        with closing(sqlite3.connect(db, isolation_level=None, timeout=5)) as conn:
            # All interpolated SQL is fixed in this fixture.
            conn.execute(f"""CREATE TRIGGER {marker} {trigger_target} WHEN {predicate}
                             BEGIN SELECT RAISE(ABORT,'{marker}'); END""")
            try:
                assert require(lab.call("logfault.emit", "Emit", {"point": point}),
                               "completed")["data"] == {"point": point}
                eventually(lambda: marker in log.read_text(encoding="utf-8", errors="replace"),
                           point + " trigger marker in kernel diagnostic")
                pending_before = pending(message)
                assert len(pending_before) == 1, pending_before
                seq = pending_before[0][0]
                got = historical(message)
                saved_cursor = cursor()
                if point == "cursor":
                    assert not got and saved_cursor < seq, (got, saved_cursor, seq)
                else:
                    assert got == [(message, "logfault", "INFO")] and saved_cursor >= seq, (got, saved_cursor, seq)
                checks[point] = {"error_observed": marker, "retained_in_spool": True,
                                 "committed_history_before_recovery": len(got),
                                 "cursor_covers_record_before_recovery": saved_cursor >= seq}
                lab.save(lab.root / "log-spool-fault-checks.json", checks)
            finally:
                conn.execute(f"DROP TRIGGER {marker}")
        eventually(lambda: cursor() >= seq and not pending(message), point + " cursor and cleanup recovered")
        assert historical(message) == [(message, "logfault", "INFO")], point
        checks[point]["history_after_retry"] = 1
    assert query(lab.db, "PRAGMA integrity_check") == [("ok",)]
    assert query(spool, "PRAGMA integrity_check") == [("ok",)]
    return checks
