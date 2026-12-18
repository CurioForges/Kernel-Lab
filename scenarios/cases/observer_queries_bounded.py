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
                "domains/python/observer_query_witness.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py"],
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
    caller_pids = set()

    def observer(label, **params):
        out = require(lab.call("sampler.query", "Query", {"label": label, "params": params}), "completed")["data"]
        result = json.loads((lab.root / f"query-{label}.json").read_text(encoding="utf-8"))
        events = result["events"]
        ids = [e["event_id"] for e in events]
        assert ids == sorted(set(ids)) and len(ids) == result["count"], result
        caller_pids.add(out["pid"])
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

    witness = lab.root / "querywitness.json"
    lab.save(witness, {"domain_id": "querywitness", "command": sys.executable, "working_dir": str(lab.root),
                       "args": [str(Path(__file__).resolve().parents[2] / "domains/python/observer_query_witness.py")],
                       "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(witness))
    if rc:
        raise RuntimeError(f"query witness attach failed: {reply}")
    lab.names.add("querywitness")
    end = time.monotonic() + 10
    while not (lab.root / "query-witness-subscribed").exists():
        if time.monotonic() >= end:
            raise RuntimeError("query witness did not subscribe")
        time.sleep(.03)

    assert observer("witnessed_result", limit=1000, **source) == cap
    witnessed_query_id = queries[-1][0]
    positive = require(lab.call("querywitness.check", "Check", {}), "completed")["data"]
    assert positive["data"]["id"] == "query-witness-control"
    assert len(caller_pids) == 1 and positive["pid"] not in caller_pids

    def captured_rows():
        trace = lab.root / "query-witness.jsonl"
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                rows = jsonl(trace)
            except (FileNotFoundError, ValueError):
                time.sleep(.03)
                continue
            if any(r["kind"] == "observation" and r["row"].get("message_id") == positive["id"]
                   and r["row"].get("status") == "completed" for r in rows):
                return rows
            time.sleep(.03)
        raise RuntimeError("independent subscriber control did not arrive")

    witness_rows = captured_rows()
    receipts = [r["row"] for r in witness_rows if r["kind"] == "receipt"]
    assert any(r.get("message_id") == positive["id"] and r.get("data") == positive["data"] for r in receipts)
    assert all(r.get("message_id") != witnessed_query_id for r in receipts)
    metadata = [r["row"] for r in witness_rows if r["kind"] == "observation"
                and r["row"].get("message_id") == witnessed_query_id]
    assert [r["status"] for r in metadata] == ["sent", "received", "started", "completed"], metadata
    assert all(r["source_domain"] == "sampler" and r["target"] == "kernel.observer" for r in metadata)
    assert metadata[-1]["details"] == {"count": len(cap)}
    assert all(not ({"data", "events", "result"} & r.keys()) and
               set(r.get("details") or {}) <= {"count"} for r in metadata), metadata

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
    assert not any(r["kind"] == "receipt" and r["row"].get("message_id") == witnessed_query_id
                   for r in captured_rows())
    ledger = snapshot(lab.db)
    assert ledger["live"] == ledger["outbox"] == 0 and not ledger["duplicate_terminal"], ledger
    return {"filter_counts": checks, "bounded_completed_query_events": len(before) + 1,
            "independent_business_calls": len(business_ids), "query_storage_clean": True,
            "stable_repeat_labels": repeat_labels, "stable_repeat_message_ids": repeat_ids,
            "witnessed_query_id": witnessed_query_id, "witness_positive_id": positive["id"],
            "witness_positive_pid": positive["pid"], "query_caller_pid": next(iter(caller_pids)),
            "witness_metadata": metadata}
