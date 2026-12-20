"""Alternating public updates retain the serving generation on rejection."""
import json

from oracles.ledger import executions, query
from scenarios.common import require

CASE = {
    "id": "rolling_alternating_updates",
    "title": "Alternating successful and failed updates on one mounted domain",
    "families": ["J04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0")
    def serving():
        rc, reply = lab.ctl("list")
        assert rc == 0, reply
        worker, = [r for r in reply["data"]["domains"] if r["domain_id"] == "worker0"]
        rc, reply = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0, reply
        route, = reply["data"]["handlers"]
        assert route["status"] == "active" and route["target"] == "worker0.echo"
        assert worker["pid"] > 0
        return worker["pid"], route["instance_id"]

    effects = []
    def call(step, generation):
        label = f"alternating-{step}"
        reply = require(lab.echo(label), "completed")
        expected = {"id": label, "role": "worker0", "generation": generation}
        assert reply["data"] == expected
        mid = reply["message_id"]
        assert mid and mid not in {r["message_id"] for r in effects}
        ((target, status, data),) = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (mid,))
        assert (target, status, json.loads(data)) == ("worker0.echo", "completed", expected)
        effects.append(dict(expected, message_id=mid, mode="echo"))

    active = serving()
    generation = "old"
    call(0, generation)
    transitions = []
    for step, candidate in enumerate(("fail", "second", "fail", "third"), 1):
        rc, receipt = lab.attach("worker0", candidate, update=True)
        after = serving()
        if candidate == "fail":
            assert rc != 0 and receipt["error"] == "update_failed", receipt
            assert after == active
        else:
            assert rc == 0 and receipt["data"]["instance_id"] == after[1], receipt
            assert after[0] != active[0] and after[1] > active[1]
            generation = candidate
        call(step, generation)
        transitions.append({"candidate": candidate, "before": active, "after": after,
                            "generation": generation})
        active = after
    assert executions(lab.root) == effects
    return {"transitions": transitions, "verified_calls": len(effects)}
