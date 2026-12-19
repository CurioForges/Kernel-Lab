"""Compare exact observer filters with independently executed business IDs."""
import json
from pathlib import Path
import sys
import time

from oracles.ledger import executions, jsonl, query
from scenarios.common import require

CASE = {
    "id": "observer_filter_intersections",
    "title": "Observer exact target/source AND across independent SDK senders",
    "families": ["H14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_query_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    for role in ("worker0", "worker1", "driver"):
        lab.attach(role)

    def attach(role, script, args, handler):
        spec = lab.root / (role + "-filter.json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(Path(__file__).resolve().parents[2] / "domains/python" / script), *args],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            _, info = lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")
            if info.get("data", {}).get("count") == 1:
                return
            time.sleep(.03)
        raise RuntimeError("fixture not ready: " + role)

    attach("driver2", "probe.py", ["driver2", "old", str(lab.root)], "batch")
    attach("sampler", "observer_query_probe.py", [], "query")
    def observe(label, filters):
        receipt = require(lab.call("sampler.query", "Query",
                                   {"label": label, "params": {"limit": 100, **filters}}), "completed")
        qid = receipt["data"]["id"]
        assert not query(lab.db, "SELECT status FROM audit WHERE message_id=?", (qid,))
        data = json.loads((lab.root / f"query-{label}.json").read_text(encoding="utf-8"))
        events = data["events"]
        assert len(events) == data["count"]
        assert [e["event_id"] for e in events] == sorted({e["event_id"] for e in events})
        return qid, events

    _, baseline = observe("source_before_work", {"source_domain": "driver"})
    assert baseline and all(e["source_domain"] == "driver" and e["target"] == "kernel.registry" for e in baseline)
    expected = {}
    for sender in ("driver", "driver2"):
        reply = require(lab.call(sender + ".batch", "Batch", {"n": 4, "concurrency": 2}), "completed")
        assert reply["data"] == {"submitted": 4}
        rows = jsonl(lab.root / (sender + "-receipts.jsonl"))
        assert len(rows) == 4
        for row in rows:
            r = row["receipt"]
            mid = r["message_id"]
            target = row["target"] + ".echo"
            assert mid not in expected and r["status"] == "completed"
            assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
                (target, "completed")]
            expected[mid] = (sender, target)
    assert {r["message_id"] for r in executions(lab.root)} == set(expected)

    identities = set()
    for label, filters, n in (
        ("target_only", {"target": "worker0.echo"}, 4),
        ("source_only", {"source_domain": "driver"}, 4),
        ("intersection", {"target": "worker0.echo", "source_domain": "driver"}, 2),
        ("other_intersection", {"target": "worker0.echo", "source_domain": "driver2"}, 2),
        ("no_prefix", {"target": "worker0.echo", "source_domain": "driv"}, 0),
    ):
        chosen = {mid: pair for mid, pair in expected.items()
                  if all(dict(zip(("source_domain", "target"), pair))[field] == value
                         for field, value in filters.items())}
        assert len(chosen) == n
        qid, events = observe(label, filters)
        assert qid not in identities
        identities.add(qid)
        if label == "source_only":
            assert events[:len(baseline)] == baseline
            events = events[len(baseline):]
        assert len(events) == 4 * n, (label, events)
        by_id = {}
        for event in events:
            mid = event["message_id"]
            assert (event["source_domain"], event["target"]) == chosen[mid]
            by_id.setdefault(mid, []).append(event["status"])
        assert by_id == dict.fromkeys(chosen, ["sent", "received", "started", "completed"])
    return {"executed": len(expected), "queries": len(identities), "matching_ids": [4, 4, 2, 2, 0]}
