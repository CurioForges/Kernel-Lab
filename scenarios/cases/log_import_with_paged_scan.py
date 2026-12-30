"""Verify independently timed progress of native log import and a real public cursor scan."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import threading
import time

from oracles.ledger import query
from oracles.storage import check_page
from scenarios.cases.log_spool_locked_database import COUNT, PREFIX, wait_for
from scenarios.cases.main_writer_lock_control import competing_writer
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "log_import_with_paged_scan",
    "title": "Committed log cursor advances while a real storage page is in progress",
    "families": ["E08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "domains/python/log_spool_load_probe.py",
                "oracles/storage.py", "oracles/ledger.py", "scenarios/storage_fixture.py",
                "scenarios/cases/log_spool_locked_database.py", "scenarios/cases/main_writer_lock_control.py"],
}
TOTAL, PAGE = 12288, 384


def run(lab):
    role = "overlapscan"
    attach_storage(lab, role)
    success(call(lab, role, op("StorageInsert", {"record_id": "control", "category": "control"}, {}))[0])
    ids = [f"r{i:05d}" for i in range(TOTAL)]
    with closing(sqlite3.connect(lab.db, timeout=5)) as seed, seed:
        seed.executemany(
            "INSERT INTO store_overlapscan (record_id,message_id,category,message_type,params,data,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ((ident, "seed-" + ident, "scan", "StorageInsert", "{}", "{}", 1, 1) for ident in ids),
        )
    fixture = Path(__file__).resolve().parents[2] / "domains/python/log_spool_load_probe.py"
    spec = lab.root / "logload-spec.json"
    lab.save(spec, {"domain_id": "logload", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("logload")
    wait_for((lab.root / "generator-ready").exists, "log source initialized", 10)
    spool = Path(str(lab.db) + ".log-spool.sqlite")
    source, = query(spool, "SELECT source_id FROM log_spool_metadata")[0]
    pattern = f"%{PREFIX}%"
    expected = [(f"{PREFIX}{i:05d}", "logload", "INFO") for i in range(COUNT)]
    uri = Path(lab.db).resolve().as_uri() + "?mode=ro"
    cursor_sql = "SELECT coalesce((SELECT last_seq FROM kernel_log_import WHERE source_id=?),0)"

    def accepted():
        rows = query(spool, "SELECT seq,record FROM pending_logs WHERE record LIKE ? ORDER BY seq", (pattern,))
        return rows if len(rows) >= COUNT and (lab.root / "emission-returned").is_file() else None

    started = threading.Event()

    def scan():
        pages = []
        cursor = None
        for i in range(0, TOTAL, PAGE):
            start = time.monotonic_ns()
            if i == 0:
                started.set()
            receipt, = call(lab, role, op("StorageQuery", {"page": True, "category": "scan",
                                                          "limit": PAGE, "cursor": cursor}))
            end = time.monotonic_ns()
            data = success(receipt)
            cursor = check_page(data, ids[i:i+PAGE], i+PAGE < TOTAL)
            pages.append({"id": receipt["message_id"], "start_ns": start, "end_ns": end,
                          "rows": len(data["items"])})
        assert len({r["id"] for r in pages}) == len(pages) == TOTAL // PAGE
        return pages

    with ThreadPoolExecutor(max_workers=1) as executor, closing(
            sqlite3.connect(uri, uri=True, timeout=5)) as observer, closing(
            sqlite3.connect(lab.db, isolation_level=None, timeout=5)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        try:
            (lab.root / "begin-bounded-emission").touch(exist_ok=False)
            rows = wait_for(accepted, "all logs accepted in spool", 180)
            assert [(r["message"], r["source_domain"], r["level"]) for _, raw in rows
                    for r in [json.loads(raw)]] == expected
            first, last = rows[0][0], rows[-1][0]
            assert competing_writer(lab.db, True) == "SQLITE_BUSY"
            assert query(lab.db, "SELECT count(*) FROM hub_logs WHERE message LIKE ?", (PREFIX + "%",)) == [(0,)]
            before, = observer.execute(cursor_sql, (source,)).fetchone()
            assert before < first
            work = executor.submit(scan)
            assert started.wait(timeout=5)
        finally:
            writer.execute("ROLLBACK")
        unlocked = time.monotonic_ns()
        transitions = []
        previous = None
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            begin = time.monotonic_ns()
            pos, = observer.execute(cursor_sql, (source,)).fetchone()
            end = time.monotonic_ns()
            if previous:
                assert pos >= previous[0]
                if pos > previous[0] and first <= previous[0] < pos < last:
                    transitions.append((previous[0], pos, previous[1], end))
            if pos >= last:
                break
            previous = (pos, begin)
            time.sleep(.0005)
        assert pos >= last, "log cursor failed to drain"
        pages = work.result(timeout=45)
    proofs = [{"page_id": p["id"], "page_begin_ns": p["start_ns"], "page_end_ns": p["end_ns"],
               "lower_seq": lo, "upper_seq": hi, "observation_begin_ns": begin, "observation_end_ns": end}
              for lo, hi, begin, end in transitions for p in pages
              if unlocked <= p["start_ns"] < begin < end < p["end_ns"]]
    lab.save(lab.root / "overlap-checkpoints.json", {"pages": pages, "transitions": transitions,
             "log_first_seq": first, "log_last_seq": last, "unlock_ns": unlocked, "proofs": proofs})
    wait_for(lambda: query(spool, "SELECT count(*) FROM pending_logs WHERE record LIKE ?", (pattern,)) == [(0,)],
             "fixed log range removed from spool", 15)
    assert query(lab.db, "SELECT message,source_domain,level FROM hub_logs WHERE message LIKE ? ORDER BY id",
                 (PREFIX + "%",)) == expected
    assert sum(r["rows"] for r in pages) == TOTAL
    if not proofs:
        raise RuntimeError("independent sampling did not bound an intermediate cursor change inside a post-release page")
    return {"log_records": len(expected), "scan_rows": TOTAL, "scan_pages": len(pages),
            "intermediate_import_transitions": len(transitions), "proved_overlaps": proofs}
