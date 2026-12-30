"""Sample the real Kernel process during three bounded mixed-policy epochs."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as wt
import json
from pathlib import Path
import time

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.bounded_mixed_delivery import attach

CASE = {
    "id": "kernel_resource_trend",
    "title": "Kernel working set and descriptor trend during bounded traffic and drain",
    "families": ["M08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/mixed_load_probe.py",
                "oracles/ledger.py", "scenarios/cases/bounded_mixed_delivery.py"],
}

MIB = 1024 * 1024
LIMITS = {"peak": [128 * MIB, 64], "drained": [96 * MIB, 24], "drained_growth": [32 * MIB, 8]}
WARMUP, EPOCHS, COUNT = 300, 3, 1800


def sample(process):
    assert process.poll() is None
    if __import__("sys").platform != "win32":
        proc = Path(f"/proc/{process.pid}")
        rss = next(line for line in (proc / "status").read_text().splitlines() if line.startswith("VmRSS:"))
        assert rss.split()[2] == "kB"
        return [int(rss.split()[1]) * 1024, sum(1 for _ in (proc / "fd").iterdir())]
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    psapi = ct.WinDLL("psapi", use_last_error=True)

    class Counters(ct.Structure):
        _fields_ = [("cb", wt.DWORD), ("faults", wt.DWORD)] + [(name, ct.c_size_t) for name in (
            "peak", "working_set", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile")]

    kernel.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = (wt.HANDLE,)
    kernel.GetProcessHandleCount.argtypes = (wt.HANDLE, ct.POINTER(wt.DWORD))
    psapi.GetProcessMemoryInfo.argtypes = (wt.HANDLE, ct.POINTER(Counters), wt.DWORD)
    handle = kernel.OpenProcess(0x410, False, process.pid)  # query + read, owned child only
    if not handle:
        raise ct.WinError(ct.get_last_error())
    try:
        counts = Counters()
        counts.cb = ct.sizeof(counts)
        handles = wt.DWORD()
        if not psapi.GetProcessMemoryInfo(handle, ct.byref(counts), counts.cb):
            raise ct.WinError(ct.get_last_error())
        if not kernel.GetProcessHandleCount(handle, ct.byref(handles)):
            raise ct.WinError(ct.get_last_error())
        return [counts.working_set, handles.value]
    finally:
        kernel.CloseHandle(handle)


def run(lab):
    attach(lab, "mixworker", "echo")
    attach(lab, "mixsource", "batch")

    def run_phase(phase, count):
        rc, reply = lab.call("mixsource.batch", "RunMixed", {"phase": phase, "count": count})
        assert rc == 0 and reply["status"] == "completed" and reply["data"] == {"count": count}, reply

    run_phase("warmup", WARMUP)
    base = sample(lab.p)
    assert all(v > 0 for v in base)
    evidence = {"baseline": base, "limits_bytes_and_count": LIMITS, "epochs": []}
    result_file = lab.root / "mix-results.jsonl"
    previous_count = WARMUP
    with ThreadPoolExecutor(max_workers=1) as pool:
        for epoch in range(EPOCHS):
            periodic = []
            future = pool.submit(run_phase, f"epoch{epoch}", COUNT)
            while not future.done():
                before = result_file.read_bytes().count(b"\n") - previous_count
                if 0 < before < COUNT:
                    values = sample(lab.p)
                    after = result_file.read_bytes().count(b"\n") - previous_count
                    if before <= after < COUNT:
                        periodic.append({"completed_before": before, "completed_after": after,
                                         "monotonic_ns": time.monotonic_ns(), "values": values})
                time.sleep(.05)
            future.result()
            assert len(periodic) >= 2, "insufficient actual during-traffic samples"
            previous_count += COUNT
            ledger = snapshot(lab.db)
            assert ledger["live"] == ledger["outbox"] == 0, ledger
            time.sleep(.25)
            drained = sample(lab.p)
            evidence["epochs"].append({"index": epoch, "periodic": periodic, "drained": drained,
                                       "completed_total": previous_count, "live": ledger["live"],
                                       "outbox": ledger["outbox"]})
            lab.save(lab.root / "resource-trend.json", evidence)

    sent = jsonl(lab.root / "mix-sent.jsonl")
    worked = jsonl(lab.root / "mix-worker.jsonl")
    results = jsonl(result_file)
    expected = {f"{phase}-{i}": ("Durable", "Volatile", "Ephemeral")[i % 3]
                for phase, n in [("warmup", WARMUP)] + [(f"epoch{i}", COUNT) for i in range(EPOCHS)]
                for i in range(n)}
    assert len({mid for _, mid, _ in sent}) == len(sent) == len(expected)
    by_label = {label: mid for label, mid, _ in sent}
    assert {label: kind for label, _, kind in sent} == expected
    assert Counter(map(tuple, worked)) == Counter(map(tuple, sent))
    assert Counter((label, r["message_id"], r["status"], r["data"]["label"]) for label, r in results) == Counter(
        (label, mid, "completed", label) for label, mid in by_label.items())
    durable = {mid: label for label, mid, kind in sent if kind == "Durable"}
    audit = query(lab.db, "SELECT message_id,status,data FROM audit WHERE message_type='Durable'")
    assert Counter((m, s, json.loads(d)["label"]) for m, s, d in audit) == Counter(
        (m, "completed", label) for m, label in durable.items())
    evidence.update(completed=len(results), authorized_retained_audit_rows=len(audit))
    lab.save(lab.root / "resource-trend.json", evidence)

    def bounded(values, baseline, limits):
        return all(0 < v <= b + limit for v, b, limit in zip(values, baseline, limits))

    for row in evidence["epochs"]:
        assert all(bounded(p["values"], base, LIMITS["peak"]) for p in row["periodic"]), row
        assert bounded(row["drained"], base, LIMITS["drained"]), row
        assert bounded(row["drained"], evidence["epochs"][0]["drained"], LIMITS["drained_growth"]), row
    return evidence
