"""Verify historical, live-only and console-only logging across concurrent domains."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time

from oracles.ledger import jsonl, query
from scenarios.common import require

CASE = {
    "id": "log_mode_isolation", "title": "Structured and process logs use the correct history/live channels",
    "families": ["H01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_mode_probe.py", "oracles/ledger.py", "scenarios/common.py"],
}
PREFIX = "lab-mode-check-"
PRODUCERS = ("logalpha", "logbeta")
HISTORY = ("normal", "stdout", "stderr", "final")


def wait_for(probe, label, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        found = probe()
        if found:
            return found
        time.sleep(.025)
    raise RuntimeError("log fixture checkpoint timed out: " + label)


def attach(lab, role, handler):
    path = lab.root / (role + ".json")
    lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/log_mode_probe.py"),
                             role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"attach {role} failed: {reply}")
    lab.names.add(role)
    wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")[1]
             .get("data", {}).get("count"), role + " route")


def run(lab, emit=None):
    attach(lab, "listener", "history")
    wait_for((lab.root / "listener-subscribed").exists, "listener subscription")
    for role in PRODUCERS:
        attach(lab, role, "emit")
    if emit is not None:
        emit(lab)
    else:
        with ThreadPoolExecutor(max_workers=len(PRODUCERS)) as pool:
            futures = {pool.submit(lab.call, role + ".emit", "Emit", {}): role for role in PRODUCERS}
            for future, role in futures.items():
                assert require(future.result(timeout=10), "completed")["data"] == {"producer": role}

    def expected(labels):
        return Counter((PREFIX + role + "-" + label, role, "WARNING" if label == "stderr" else "INFO",
                        "SUBPROCESS" if label in {"stdout", "stderr"} else "DOMAIN")
                       for role in PRODUCERS for label in labels)

    expected_live = expected((*HISTORY, "ephemeral"))
    expected_history = expected(HISTORY)

    def capture():
        # The producer may still be appending the last JSONL record.
        try:
            rows = jsonl(lab.root / "live-logs.jsonl")
        except ValueError:
            return None
        return rows if len(rows) >= sum(expected_live.values()) else None

    def keyed(rows):
        return Counter((r["message"], r["source_domain"], r["level"], r["layer"]) for r in rows)

    live = wait_for(capture, "subscriber got structured, process and ephemeral records")
    assert keyed(live) == expected_live, live
    ephemerals = [r for r in live if r["message"].endswith("-ephemeral")]
    assert len(ephemerals) == 2 and all(r["ephemeral"] and r["key"] == "work" and r["frac"] == .5
                                        for r in ephemerals), ephemerals
    assert all(r["phase"] == "test-phase" for r in live if r["message"].endswith("-normal"))

    def disk():
        rows = query(lab.db, "SELECT message,source_domain,level,layer FROM hub_logs WHERE message LIKE ?",
                     (PREFIX + "%",))
        return rows if len(rows) >= sum(expected_history.values()) else None

    expected_rows = wait_for(disk, "journal imported to independent history")
    assert Counter(expected_rows) == expected_history, expected_rows
    page = require(lab.call("listener.history", "History", {}), "completed")["data"]
    assert keyed(page["logs"]) == expected_history and page["total"] == len(expected_rows), page
    assert not page["has_more"] and page["next_before_id"] is None, page
    assert keyed(jsonl(lab.root / "live-logs.jsonl")) == expected_live, "extra or duplicate live records"
    assert Counter(disk()) == expected_history, "extra or duplicate historical records"
    return {"producers": list(PRODUCERS), "historical_records": len(expected_rows),
            "live_records": len(live), "live_only_ephemeral": len(ephemerals),
            "console_only_excluded_from_both": len(PRODUCERS)}
