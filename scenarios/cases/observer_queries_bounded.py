"""Observe a large fact window and ensure queries never replay their own result payload."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "observer_queries_bounded", "title": "Observer exact filters, limits and bounded query self-observation",
    "families": ["H09", "H14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_query_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/recovery_fixture.py"],
}


def run(lab):
    for role in ("worker0", "worker1", "driver"):
        lab.attach(role)
    path = lab.root / "sampler.json"
    lab.save(path, {"domain_id": "sampler", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/observer_query_probe.py")],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"sampler attach failed: {result}")
    lab.names.add("sampler")
    end = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", "sampler.query", "--json")[1].get("data", {}).get("count"):
        if time.monotonic() >= end:
            raise RuntimeError("sampler did not become available")
        time.sleep(.04)
    require(lab.call("driver.batch", "Batch", {"n": 280, "concurrency": 16}), "completed")
    sent = jsonl(lab.root / "driver-receipts.jsonl")
    assert len(sent) == 280 and all(x["receipt"]["status"] == "completed" for x in sent)
    business_ids = {x["receipt"]["message_id"] for x in sent}
    assert len(business_ids) == len(sent)
    arbitrary = sent[len(sent) // 2]
    message = arbitrary["receipt"]["message_id"]

    checks = {}
    queries = []

    def observer(label, **params):
        out = require(lab.call("sampler.query", "Query", {"label": label, "params": params}), "completed")["data"]
        result = json.loads((lab.root / f"query-{label}.json").read_text(encoding="utf-8"))
        events = result["events"]
        ids = [e["event_id"] for e in events]
        assert ids == sorted(set(ids)) and len(ids) == result["count"], result
        queries.append((out["id"], len(events)))
        checks[label] = len(events)
        return events

    source = {"source_domain": "driver"}
    default = observer("default", **source)
    cap = observer("cap", limit=1000, **source)
    high = observer("over_cap", limit=2000, **source)
    assert len(default) == 100 and len(cap) == len(high) == 1000
    assert cap == high and default == cap[-100:]
    assert all(r["source_domain"] == "driver" and r["message_id"] in business_ids for r in cap)
    assert len({r["message_id"] for r in cap}) < len(business_ids), "cap should retain only part of the source window"
    # Same public request and same history slice, not merely equal counts.
    repeat_labels = [f"repeat_{i}" for i in range(4)]
    for label in repeat_labels:
        assert observer(label, limit=1000, **source) == cap
    repeat_ids = [mid for mid, _ in queries[-len(repeat_labels):]]
    assert len(set(repeat_ids)) == len(repeat_labels)
    assert not observer("zero", limit=0, **source)
    one = observer("exact_id", message_id=message)
    assert [e["status"] for e in one] == ["sent", "received", "started", "completed"], one
    assert all(e["target"] == arbitrary["target"] + ".echo" and e["source_domain"] == "driver" for e in one)
    assert observer("intersection", message_id=message, target=arbitrary["target"] + ".echo", **source) == one
    assert not observer("wrong_source", message_id=message, source_domain="worker0")
    assert not observer("wrong_target", message_id=message, target="worker9.echo")
    assert {e["target"] for e in observer("target", target="worker0.echo", limit=12)} == {"worker0.echo"}
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (message,)) == [("completed",)]

    runtime = require(lab.call("sampler.query", "Query", {"runtime": True, "label": "runtime", "params": {"domain": "worker0"}}),
                      "completed")["data"]
    runtime_data = json.loads((lab.root / "query-runtime.json").read_text(encoding="utf-8"))
    assert len(runtime_data["domains"]) == 1
    before = list(queries)
    observed = observer("query_receipts", target="kernel.observer", source_domain="sampler", limit=200)
    for mid, count in before:
        own = [e for e in observed if e["message_id"] == mid]
        assert [e["status"] for e in own] == ["sent", "received", "started", "completed"], own
        assert own[-1]["details"] == {"count": count}, own[-1]
    captured = observer("runtime_receipt", message_id=runtime["id"])
    assert [e["status"] for e in captured] == ["sent", "received", "started", "completed"], captured
    assert captured[-1]["details"] == {"count": 1}, captured[-1]
    for mid in [r[0] for r in queries] + [runtime["id"]]:
        rows = state(lab.db, mid)
        assert not rows["live"] and not rows["audit"] and not rows["outbox"], rows
    ledger = snapshot(lab.db)
    assert ledger["live"] == ledger["outbox"] == 0 and not ledger["duplicate_terminal"], ledger
    return {"filter_counts": checks, "bounded_completed_query_events": len(before) + 1,
            "independent_business_calls": len(business_ids), "query_storage_clean": True,
            "stable_repeat_labels": repeat_labels, "stable_repeat_message_ids": repeat_ids}
