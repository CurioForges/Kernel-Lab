"""Verify live handler discovery while an independent main-DB writer holds its lock."""
from contextlib import closing
import sqlite3
import time

from oracles.ledger import executions, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "main_writer_lock_control", "title": "Handler discovery remains live under isolated SQLite writer lock",
    "families": ["E08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
LOCK_SECONDS_BEFORE_PROBE = 3


def competing_writer(db, expected_busy):
    with closing(sqlite3.connect(db, isolation_level=None, timeout=0)) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if not expected_busy or exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                raise
            return exc.sqlite_errorname
        else:
            connection.execute("ROLLBACK")
            assert not expected_busy, "independent competing writer acquired the lock"
            return "acquired"


def run(lab):
    lab.attach("worker0")
    target = "worker0.echo"

    def discovery():
        rc, reply = lab.cli("control", "handlers", "--target", target, "--json", "--pipe", lab.pipe, timeout=6)
        assert rc == 0 and reply.get("data", {}).get("count") == 1, reply
        return reply["data"]

    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1]
             .get("data", {}).get("count"), "worker route ready")
    baseline = discovery()
    before = require(lab.echo("writer-lock-before"), "completed")
    with closing(sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as held:
        held.execute("BEGIN IMMEDIATE")
        acquired = time.monotonic()
        acquired_unix_ns = time.time_ns()
        first_busy = competing_writer(lab.db, True)
        try:
            time.sleep(LOCK_SECONDS_BEFORE_PROBE)
            started = time.monotonic()
            assert discovery() == baseline
            finished = time.monotonic()
            last_busy = competing_writer(lab.db, True)
            assert held.in_transaction
        finally:
            held.execute("ROLLBACK")
            released = time.monotonic()
            released_unix_ns = time.time_ns()
    assert acquired < started < finished < released
    after_control = discovery()
    assert after_control == baseline
    after = require(lab.echo("writer-lock-after"), "completed")
    stored = query(lab.db, "SELECT status FROM audit WHERE message_id=?", (after["message_id"],))
    assert stored == [("completed",)], stored
    assert before["message_id"] != after["message_id"]
    assert [(row["id"], row["message_id"]) for row in executions(lab.root)] == [
        ("writer-lock-before", before["message_id"]), ("writer-lock-after", after["message_id"])]
    # The kernel's background importer can momentarily acquire the writer after release.
    # Retry the independent contender without confusing that with the held lock.
    def writer_available():
        try:
            return competing_writer(lab.db, False)
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                raise
            return None

    assert wait_for(writer_available, "independent writer available after release") == "acquired"
    return {"driver": "main SQLite BEGIN IMMEDIATE", "sqlite_competing_writer": [first_busy, last_busy, "acquired"],
            "writer_acquired_unix_ns": acquired_unix_ns, "writer_released_unix_ns": released_unix_ns,
            "control_started_after_acquire_seconds": started-acquired,
            "control_finished_before_release_seconds": released-finished,
            "writer_held_seconds": released-acquired, "discovery_count": baseline["count"],
            "business_before": before["message_id"], "business_after": after["message_id"]}
