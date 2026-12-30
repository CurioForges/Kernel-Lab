"""Run one observer query and one runtime query over a controlled native history."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "observer_runtime_single_reads", "title": "Single public QueryObserver and QueryRuntime calls",
    "families": ["H09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_query_probe.py",
                "oracles/ledger.py",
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


    def call_read(label, payload):
        reply = require(lab.call("sampler.query", "Query", dict(payload, label=label)), "completed")
        return reply, json.loads((lab.root / f"query-{label}.json").read_bytes())

    old = query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (message,))
    assert old == [(arbitrary["target"] + ".echo", "completed")]
    first, view = call_read("one_observer", {"params": {"message_id": message}})
    expected = ["sent", "received", "started", "completed"]
    assert view["count"] == 4 and [e["status"] for e in view["events"]] == expected
    ids = [e["event_id"] for e in view["events"]]
    assert ids == sorted(set(ids))
    assert all(e["message_id"] == message and e["source_domain"] == "driver"
               and e["target"] == old[0][0] for e in view["events"])

    rc, listing = lab.ctl("list")
    assert rc == 0
    [row] = [r for r in listing["data"]["domains"] if r["domain_id"] == "worker0"]
    rc, handlers = lab.ctl("handlers", "--target", "worker0.echo", "--json")
    assert rc == 0
    [route] = handlers["data"]["handlers"]
    second, view = call_read("one_runtime", {"runtime": True, "params": {"domain": "worker0"}})
    [runtime] = view["domains"]
    assert view["domain"] == runtime and view["count"] == 1
    assert runtime["domain_id"] == "worker0" and runtime["status"].lower() == row["status"].lower() == "active"
    assert runtime["instance_id"] == route["instance_id"] and runtime["process"]["pid"] == row["pid"]
    assert "worker0.echo" in runtime["routes"]
    assert first["data"]["id"] != second["data"]["id"]
    for receipt in (first, second):
        assert all(not values for values in state(lab.db, receipt["data"]["id"]).values())
    assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (message,)) == old
    return {"business_history": len(business_ids), "observer_calls": 1, "runtime_calls": 1,
            "selected_business_id": message}
