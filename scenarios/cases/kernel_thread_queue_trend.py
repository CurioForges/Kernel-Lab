"""Track Kernel threads and persisted pending rows during bounded mixed traffic."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import ctypes as ct
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import time

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.bounded_mixed_delivery import attach

CASE = {
    "id": "kernel_thread_queue_trend", "title": "Kernel thread and durable pending-row trend",
    "families": ["M08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/mixed_load_probe.py",
                "oracles/ledger.py", "scenarios/cases/bounded_mixed_delivery.py"],
}
WARMUP, EPOCHS, COUNT = 300, 3, 1800
IN_FLIGHT = 8
LIMITS = {"threads_peak_delta": 32, "threads_drained_delta": 16, "threads_drain_growth": 8,
          "live_rows": IN_FLIGHT + 1, "outbox_rows": IN_FLIGHT + 1}


def thread_count(pid):
    if sys.platform != "win32":
        row = next(r for r in Path(f"/proc/{pid}/status").read_text().splitlines()
                   if r.startswith("Threads:"))
        return int(row.split()[1])

    class Entry(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD),
                    ("heap", ct.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD),
                    ("parent", wt.DWORD), ("priority", wt.LONG), ("flags", wt.DWORD),
                    ("exe", wt.WCHAR * 260)]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = (wt.DWORD, wt.DWORD)
    kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = (wt.HANDLE,)
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = (wt.HANDLE, ct.POINTER(Entry))
    handle = kernel.CreateToolhelp32Snapshot(0x2, 0)
    if handle == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        row = Entry()
        row.size = ct.sizeof(row)
        success = kernel.Process32FirstW(handle, ct.byref(row))
        while success:
            if row.pid == pid:
                return row.threads
            success = kernel.Process32NextW(handle, ct.byref(row))
        raise AssertionError("owned Kernel PID absent from the OS process snapshot")
    finally:
        kernel.CloseHandle(handle)


def run(lab):
    attach(lab, "mixworker", "echo")
    attach(lab, "mixsource", "batch")
    pid = lab.p.pid

    def run_phase(phase, count):
        rc, reply = lab.call("mixsource.batch", "RunMixed", {"phase": phase, "count": count})
        assert rc == 0 and reply["status"] == "completed" and reply["data"] == {"count": count}, reply

    def observation():
        assert lab.p.pid == pid and lab.p.poll() is None
        threads = thread_count(pid)
        ((live, outbox),) = query(lab.db, "SELECT (SELECT count(*) FROM messages),"
                                  "(SELECT count(*) FROM kernel_outbox)")
        return dict(threads=threads, live=live, outbox=outbox)

    def drained():
        seen = observation()
        assert seen["threads"] > 0 and seen["live"] == seen["outbox"] == 0, seen
        return seen

    run_phase("warmup", WARMUP)
    baseline = drained()
    result_file = lab.root / "mix-results.jsonl"
    evidence = {"baseline": baseline, "limits": LIMITS, "epochs": []}
    with ThreadPoolExecutor(max_workers=1) as pool:
        for epoch in range(EPOCHS):
            previous = WARMUP + epoch * COUNT
            samples = []
            future = pool.submit(run_phase, f"epoch{epoch}", COUNT)
            while not future.done():
                before = result_file.read_bytes().count(b"\n") - previous
                if 0 < before < COUNT:
                    row = observation()
                    after = result_file.read_bytes().count(b"\n") - previous
                    if before <= after < COUNT:
                        samples.append(dict(row, before=before, after=after, at_ns=time.monotonic_ns()))
                time.sleep(.025)
            future.result()
            time.sleep(.25)
            settled = drained()
            evidence["epochs"].append({"samples": samples, "drained": settled})
            lab.save(lab.root / "thread-queue-trend.json", evidence)
            assert len(samples) >= 2 and any(x["live"] > 0 for x in samples), samples
            assert all(0 < x["threads"] <= baseline["threads"] + LIMITS["threads_peak_delta"]
                       and 0 <= x["live"] <= LIMITS["live_rows"]
                       and 0 <= x["outbox"] <= LIMITS["outbox_rows"] for x in samples), samples
            assert settled["threads"] <= baseline["threads"] + LIMITS["threads_drained_delta"], settled
            assert settled["threads"] <= evidence["epochs"][0]["drained"]["threads"] + LIMITS["threads_drain_growth"]

    sent = jsonl(lab.root / "mix-sent.jsonl")
    worked = jsonl(lab.root / "mix-worker.jsonl")
    results = jsonl(result_file)
    expected = {f"{phase}-{i}": ("Durable", "Volatile", "Ephemeral")[i % 3]
                for phase, n in [("warmup", WARMUP)] + [(f"epoch{i}", COUNT) for i in range(EPOCHS)]
                for i in range(n)}
    assert len({mid for _, mid, _ in sent}) == len(sent) == len(expected)
    assert {label: kind for label, _, kind in sent} == expected
    assert Counter(map(tuple, worked)) == Counter(map(tuple, sent))
    assert Counter((label, r["message_id"], r["status"], r["data"]["label"]) for label, r in results) == Counter(
        (label, mid, "completed", label) for label, mid, _ in sent)
    audit = query(lab.db, "SELECT message_id,status,data FROM audit WHERE message_type='Durable'")
    assert Counter((m, s, json.loads(d)["label"]) for m, s, d in audit) == Counter(
        (mid, "completed", label) for label, mid, kind in sent if kind == "Durable")
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and not final["duplicate_terminal"]
    assert final["live"] == final["outbox"] == 0
    evidence.update(completed=len(results), authorized_retained_audit_rows=len(audit))
    lab.save(lab.root / "thread-queue-trend.json", evidence)
    return evidence
