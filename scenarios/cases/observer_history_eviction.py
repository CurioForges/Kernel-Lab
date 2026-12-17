"""Verify that real observer history eviction does not alter durable business facts."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.common import require

CASE = {
    "id": "observer_history_eviction", "title": "Observer history evicts old phases without changing durable outcomes",
    "families": ["H14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_query_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}

PHASES = ["sent", "received", "started", "completed"]
LOAD = 2600


def run(lab):
    for role in ("worker0", "worker1", "driver"):
        lab.attach(role)
    spec = lab.root / "sampler.json"
    lab.save(spec, {"domain_id": "sampler", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/observer_query_probe.py")],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"sampler attach failed: {reply}")
    lab.names.add("sampler")
    deadline = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", "sampler.query", "--json")[1].get("data", {}).get("count"):
        if time.monotonic() >= deadline:
            raise RuntimeError("sampler did not register")
        time.sleep(.04)

    def observe(label, mid):
        out = require(lab.call("sampler.query", "Query",
                               {"label": label, "params": {"message_id": mid, "limit": 1000}}),
                      "completed")["data"]
        result = json.loads((lab.root / f"query-{label}.json").read_text(encoding="utf-8"))
        events = result["events"]
        assert result["count"] == len(events)
        assert all(e["message_id"] == mid for e in events)
        assert [e["event_id"] for e in events] == sorted({e["event_id"] for e in events})
        return out["id"], events

    def audit(mid):
        return query(lab.db, "SELECT * FROM audit WHERE message_id=?", (mid,))

    old = require(lab.echo("before-ring-eviction"), "completed")["message_id"]
    _, before = observe("full_before", old)
    assert [e["status"] for e in before] == PHASES
    old_audit = audit(old)
    assert len(old_audit) == 1 and query(lab.db, "SELECT status FROM audit WHERE message_id=?", (old,)) == [("completed",)]

    result = require(lab.call("driver.batch", "Batch", {"n": LOAD, "concurrency": 16}), "completed")
    assert result["data"] == {"submitted": LOAD}
    batch = jsonl(lab.root / "driver-receipts.jsonl")
    assert len(batch) == LOAD and all(r["receipt"]["status"] == "completed" for r in batch)
    assert len({r["receipt"]["message_id"] for r in batch}) == LOAD

    fresh = require(lab.echo("after-ring-eviction"), "completed")["message_id"]
    empty_query, after = observe("old_after_load", old)
    full_query, current = observe("recent_after_load", fresh)
    assert after == [], after
    assert [e["status"] for e in current] == PHASES
    gap = current[0]["event_id"] - before[-1]["event_id"]
    assert gap > 10_000, gap

    for label, mid, n in (("empty_query_receipt", empty_query, 0), ("full_query_receipt", full_query, 4)):
        _, receipt = observe(label, mid)
        assert [e["status"] for e in receipt] == PHASES
        assert receipt[-1]["details"] == {"count": n}, receipt[-1]
        assert not audit(mid), "observer query should not create a durable business outcome"
    assert audit(old) == old_audit
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (fresh,)) == [("completed",)]
    witness = [r["message_id"] for r in executions(lab.root)
               if r["id"] in ("before-ring-eviction", "after-ring-eviction")]
    assert witness == [old, fresh], witness
    return {"business_load": LOAD, "observed_event_id_gap": gap, "old_phases_before": len(before),
            "old_phases_after": len(after), "fresh_phases": len(current), "durable_audit_unchanged": True,
            "query_terminal_details_count_only": True}
