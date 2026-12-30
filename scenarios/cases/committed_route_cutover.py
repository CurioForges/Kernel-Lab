"""Check the published route and request schema after committed cutover."""
import json
import sys
from pathlib import Path

from oracles.ledger import jsonl
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "committed_route_cutover", "title": "Removed, retained, and added routes at committed cutover",
    "families": ["J03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/cutover_routes_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py",
                "scenarios/recovery_fixture.py"],
}


def run(lab):
    def spec(gen):
        path = lab.root / f"{gen}.json"
        worker = Path(__file__).resolve().parents[2] / "domains/python/cutover_routes_probe.py"
        lab.save(path, {"domain_id": "worker", "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(worker), gen, str(lab.root)],
                        "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        return str(path)

    def route(name):
        rc, reply = lab.ctl("handlers", "--target", f"worker.{name}", "--json")
        assert rc == 0, reply
        data = reply["data"]
        assert data["count"] == len(data["handlers"]), data
        return data["handlers"]

    def check_projection(gen, present, absent):
        rows = [route(name) for name in present]
        assert all(len(row) == 1 for row in rows), rows
        assert not route(absent)
        ids = set()
        for name, (row,) in zip(present, rows, strict=True):
            assert row["target"] == f"worker.{name}" and row["status"] == "active", row
            ids.add(row["instance_id"])
            message, = row["contract"]["messages"]
            assert message["data_schema"]["required"] == ["legacy" if gen == "old" else "current"]
            assert message["result_schema"]["required"] == [f"{gen}_result"]
        assert len(ids) == 1
        return ids.pop()

    effects = []
    ids = set()

    def call(name, field, value, status, gen=None):
        reply = require(lab.call(f"worker.{name}", "Work", {field: value}), status)
        mid = reply["message_id"]
        assert mid not in ids
        ids.add(mid)
        if gen:
            assert reply["data"] == {f"{gen}_result": value}
            effects.append([mid, gen, name, value])
        elif status == "target_invalid":
            assert reply["data"]["error"] == "target_not_found_or_inactive"
        durable = state(lab.db, mid)
        assert not durable["live"] and not durable["outbox"]
        assert [(r[0], json.loads(r[1])) for r in durable["audit"]] == [(status, reply["data"])]

    assert lab.ctl("attach", "--spec", spec("old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: route("work"), "old routes registered")
    before = check_projection("old", ("work", "retire"), "arrive")
    call("retire", "legacy", "before-retired", "completed", "old")
    call("work", "legacy", "before-retained", "completed", "old")
    call("arrive", "current", "before-missing", "target_invalid")

    assert lab.ctl("update", "worker", "--spec", spec("new"))[0] == 0
    after = check_projection("new", ("work", "arrive"), "retire")
    assert before != after
    call("retire", "legacy", "after-removed", "target_invalid")
    call("work", "legacy", "after-stale", "contract_invalid")
    call("arrive", "legacy", "after-stale-new", "contract_invalid")
    call("work", "current", "after-retained", "completed", "new")
    call("arrive", "current", "after-added", "completed", "new")
    assert jsonl(lab.root / "route-effects.jsonl") == effects
    return {"previous_instance": before, "active_instance": after, "calls": len(ids), "effects": len(effects)}
