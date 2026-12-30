"""Check explicit calls on both sides of registration and unregistration."""
from oracles.ledger import jsonl, query
from scenarios.common import require

CASE = {
    "id": "registration_call_boundaries",
    "title": "Before and after route registration and unregistration",
    "families": ["B08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker1", "peer")
    expected = {"worker0": [], "worker1": []}

    def sample(phase, active):
        instances = {}
        for role, generation in (("worker0", "registered" if active else None), ("worker1", "peer")):
            target = role + ".echo"
            rc, reply = lab.ctl("handlers", "--view", "full", "--target", target, "--json")
            assert rc == 0, reply
            data = reply["data"]
            label = phase + "-" + role
            if generation is None:
                assert data["count"] == 0 and data["routes"] == data["handlers"] == [], data
                require(lab.echo(label, target=target), "target_invalid")
                continue
            item, = data["handlers"]
            assert data["count"] == 1 and data["routes"] == [target]
            assert (item["target"], item["status"]) == (target, "active"), item
            message, = item["contract"]["messages"]
            assert message["message_type"] == "Echo", message
            receipt = require(lab.echo(label, target=target), "completed")
            body = {"id": label, "role": role, "generation": generation}
            assert receipt["data"] == body, receipt
            mid = receipt["message_id"]
            assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
                (target, "completed")]
            expected[role].append(dict(body, mode="echo", message_id=mid))
            instances[role] = item["instance_id"]
        return instances

    samples = [sample("before-register", False)]
    lab.attach("worker0", "registered")
    samples += [sample("after-register", True), sample("before-unregister", True)]
    rc, reply = lab.ctl("detach", "worker0")
    assert rc == 0, reply
    lab.names.remove("worker0")
    samples.append(sample("after-unregister", False))
    assert samples[1] == samples[2] and samples[0] == samples[3]
    assert len({row["worker1"] for row in samples}) == 1
    assert samples[1]["worker0"] != samples[1]["worker1"]
    for role in expected:
        assert jsonl(lab.root / (role + "-executions.jsonl")) == expected[role]
    return {"checkpoints": 4, "completed": 6, "unknown_target": 2, "during": False}

