"""Run an actual cursor scan alongside independent SDK storage queries."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
import threading
import time

from oracles.ledger import query
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "paged_scan_unrelated_query", "title": "Independent queries complete during an active paged scan",
    "families": ["E08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/storage.py",
                "oracles/ledger.py", "scenarios/storage_fixture.py"],
}
TOTAL, PAGE, PROBES = 12288, 384, 8


def run(lab):
    scan, probe = "scanload", "scanprobe"
    for role in (scan, probe):
        attach_storage(lab, role)
        success(call(lab, role, op("StorageInsert", {"record_id": "probe", "category": "control"},
                                  {"owner": role}))[0])
    ids = [f"r{i:05d}" for i in range(TOTAL)]
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn, conn:
        conn.executemany(
            "INSERT INTO store_scanload "
            "(record_id,message_id,category,message_type,params,data,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ((ident, "seed-" + ident, "scan", "StorageInsert", "{}", "{}", 1, 1) for ident in ids),
        )
    assert query(lab.db, "SELECT record_id FROM store_scanload WHERE category=? ORDER BY record_id",
                 ("scan",)) == [(ident,) for ident in ids]
    ready = threading.Barrier(2, timeout=8)
    pages, probes = [], []

    def fetch_pages():
        cursor = None
        for i in range(0, TOTAL, PAGE):
            if i == PAGE:
                ready.wait()
            started = time.monotonic_ns()
            receipt, = call(lab, scan, op("StorageQuery", {"page": True, "category": "scan",
                                                          "limit": PAGE, "cursor": cursor}))
            finished = time.monotonic_ns()
            data = success(receipt)
            cursor = check_page(data, ids[i:i+PAGE], i+PAGE < TOTAL)
            pages.append({"id": receipt["message_id"], "start_ns": started, "end_ns": finished,
                          "rows": len(data["items"]), "has_more": data["has_more"]})

    def unrelated_query():
        ready.wait()
        for _ in range(PROBES):
            started = time.monotonic_ns()
            receipt, = call(lab, probe, op("StorageQuery", {"page": True, "category": "control", "limit": 1}))
            finished = time.monotonic_ns()
            data = success(receipt)
            check_page(data, ["probe"], False)
            assert data["items"][0]["data"] == {"owner": probe}, data
            probes.append({"id": receipt["message_id"], "start_ns": started, "end_ns": finished})

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(fetch_pages), pool.submit(unrelated_query)
        a.result()
        b.result()
    assert len(pages) == TOTAL // PAGE and sum(p["rows"] for p in pages) == TOTAL
    assert len({r["id"] for r in pages + probes}) == len(pages) + len(probes)
    during = [q["id"] for q in probes if any(
        max(q["start_ns"], p["start_ns"]) < min(q["end_ns"], p["end_ns"])
        for p in pages[1:-1]) and q["end_ns"] < pages[-1]["start_ns"]]
    assert during, "no probe overlapped an actual intermediate page call and finished before final page"
    return {"scan_rows": TOTAL, "pages": pages, "unrelated_probes": probes,
            "completed_before_final_page_with_call_overlap": during}
