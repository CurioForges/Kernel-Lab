"""Reconcile deterministic policy mix with sender, target, terminal and SQLite journals."""
from collections import Counter
import json
import os
from pathlib import Path
import sys
import time

from oracles.ledger import jsonl, query, snapshot

CASE = {
    "id": "bounded_mixed_delivery", "title": "Bounded 10k mixed-policy SDK delivery and same-instance reload",
    "families": ["E10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/mixed_load_probe.py", "oracles/ledger.py"],
}


def attach(lab, role, handler):
    config = lab.root / f"{role}.json"
    lab.save(config, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                      "args": [str(Path(__file__).resolve().parents[2] / "domains/python/mixed_load_probe.py"),
                               role, str(lab.root)],
                      "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(config))
    if rc:
        raise RuntimeError(f"attach failed for {role}: {reply}")
    lab.names.add(role)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        rc, reply = lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")
        if rc == 0 and reply.get("data", {}).get("count") == 1:
            return
        time.sleep(.05)
    raise RuntimeError(f"no advertised handler for {role}")


def run(lab):
    attach(lab, "mixworker", "echo")
    attach(lab, "mixsource", "batch")
    first = 30 if os.environ.get("LAB_MIX_SMOKE") == "1" else 10000
    phases = (("load", first), ("reload", 30))
    stats = {}
    expected = {}
    ids = set()
    limits = (("Durable", 0), ("Volatile", 1), ("Ephemeral", 2))

    for phase, n in phases:
        started = time.monotonic()
        rc, reply = lab.call("mixsource.batch", "RunMixed", {"phase": phase, "count": n})
        assert rc == 0 and reply["status"] == "completed" and reply["data"] == {"count": n}, reply
        expected.update({f"{phase}-{i}": next(kind for kind, mod in limits if i % 3 == mod) for i in range(n)})
        sent = jsonl(lab.root / "mix-sent.jsonl")
        worked = jsonl(lab.root / "mix-worker.jsonl")
        results = jsonl(lab.root / "mix-results.jsonl")
        assert Counter(row[0] for row in sent) == Counter(expected.keys()), "submission labels missing or duplicated"
        assert Counter(map(tuple, worked)) == Counter(map(tuple, sent)), "worker delivery does not match submissions"
        assert Counter(row[0] for row in results) == Counter(expected.keys()), "terminal labels missing or duplicated"
        by_label = {label: (mid, kind) for label, mid, kind in sent}
        ids = {mid for mid, _ in by_label.values()}
        assert len(ids) == len(expected) and all(ids), "missing or reused request ID"
        for label, receipt in results:
            mid, kind = by_label[label]
            assert kind == expected[label], (label, kind)
            assert (receipt["message_id"], receipt["status"], receipt["data"]) == (
                mid, "completed", {"label": label}), (label, receipt)
        audits = query(lab.db, "SELECT message_id, message_type, status, data FROM audit")
        actual = Counter((mid, kind, status, json.loads(data)["label"]) for mid, kind, status, data in audits
                         if mid in ids or kind in dict(limits))
        durable = Counter((mid, kind, "completed", label) for label, (mid, kind) in by_label.items()
                          if kind == "Durable")
        assert actual == durable, "durable history differs from independent expected records"
        ledger = snapshot(lab.db)
        assert ledger["integrity"] == [("ok",)] and not ledger["duplicate_terminal"], ledger
        assert ledger["live"] == ledger["outbox"] == 0, ledger
        stats[phase] = {"accepted": n, "processed": n, "terminal": n,
                        "policies": dict(Counter(expected[f"{phase}-{i}"] for i in range(n))),
                        "cumulative_durable_records": len(durable), "live": ledger["live"],
                        "outbox": ledger["outbox"], "elapsed_seconds": round(time.monotonic() - started, 3)}
        lab.save(lab.root / "mixed-reconciliation.json", stats)
    return {"phases": stats, "max_in_flight": 8, "policy_assignment": "index modulo 3, Durable/Volatile/Ephemeral"}
