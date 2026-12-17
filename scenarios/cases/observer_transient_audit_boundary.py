"""Prove that observed query phases are transient while a business outcome persists."""
import json
import sys
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "observer_transient_audit_boundary",
    "title": "Transient observer phases do not grow durable business audit",
    "families": ["H08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_query_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
PHASES = ["sent", "received", "started", "completed"]


def run(lab):
    def mount_sampler():
        path = lab.root / "sampler-spec.json"
        lab.save(path, {"domain_id": "sampler", "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(Path(__file__).resolve().parents[2] / "domains/python/observer_query_probe.py")],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        assert rc == 0, reply
        lab.names.add("sampler")
        wait_for(lambda: lab.ctl("handlers", "--target", "sampler.query", "--json")[1]
                 .get("data", {}).get("count"), "sampler ready")

    wrappers = []
    observer_ids = []

    def observe(label, mid, phases):
        receipt = require(lab.call("sampler.query", "Query", {"label": label,
                          "params": {"message_id": mid, "limit": 32}}), "completed")
        result = json.loads((lab.root / f"query-{label}.json").read_bytes())
        events = result["events"]
        assert result["count"] == len(events)
        assert [e["status"] for e in events] == phases, events
        assert all(e["message_id"] == mid for e in events)
        wrappers.append(receipt["message_id"])
        observer_ids.append(receipt["data"]["id"])
        return observer_ids[-1]

    def audit():
        return query(lab.db, "SELECT message_id,status,data FROM audit ORDER BY message_id")

    def check_audit(business_ids):
        assert len(set(wrappers + observer_ids + business_ids)) == len(wrappers + observer_ids + business_ids)
        expected = set(wrappers + business_ids)
        assert [(mid, status) for mid, status, _ in audit()] == [(mid, "completed") for mid in sorted(expected)]

    lab.attach("worker0")
    mount_sampler()
    original = require(lab.echo("observer-audit-before"), "completed")["message_id"]
    saved = audit()
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (original,)) == [("completed",)]
    first = observe("business", original, PHASES)
    previous = first
    for n in range(12):
        previous = observe(f"observer_{n}", previous, PHASES)
    check_audit([original])
    persisted_before_restart = audit()

    lab.close()
    lab.start()
    lab.attach("worker0")
    mount_sampler()
    assert audit() == persisted_before_restart, "restart changed durable business history"
    observe("cold_observer_id", first, [])
    observe("cold_business_id", original, [])
    check_audit([original])
    fresh = require(lab.echo("observer-audit-after"), "completed")["message_id"]
    assert fresh != original
    observe("fresh_business_id", fresh, PHASES)
    check_audit([original, fresh])
    assert next(row for row in audit() if row[0] == original) == saved[0]
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (fresh,)) == [("completed",)]
    assert [(r["id"], r["message_id"]) for r in executions(lab.root)
            if r["id"].startswith("observer-audit-")] == [
               ("observer-audit-before", original), ("observer-audit-after", fresh)]
    return {"observer_ids_seen_before_restart": 12, "durable_wrapper_ids": wrappers, "transient_query_ids": observer_ids,
            "cold_observer_phases": 0, "cold_business_phases": 0,
            "original_business_id": original, "fresh_business_id": fresh, "first_observer_id": first}
