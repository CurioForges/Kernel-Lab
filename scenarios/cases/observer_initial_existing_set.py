"""Compare the actual first subscription snapshot to an unchanged live domain set."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.common import require

CASE = {
    "id": "observer_initial_existing_set",
    "title": "First observer snapshot includes the complete pre-existing domain set",
    "families": ["H10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py",
                "domains/python/observer_initial_probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    workers = ("worker0", "worker1")
    for role in workers:
        lab.attach(role, "existing")
    spec = lab.root / "firstobserver.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/observer_initial_probe.py"
    lab.save(spec, {"domain_id": "firstobserver", "command": sys.executable,
                    "working_dir": str(lab.root), "args": [str(fixture)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("firstobserver")

    roles = {"worker0": "echo", "worker1": "echo", "firstobserver": "subscribe"}

    def snapshot():
        rc, reply = lab.ctl("snapshot")
        assert rc == 0 and reply["ok"], reply
        rows = reply["data"]["domains"]
        assert all(r["status"].lower() == "active" for r in rows), rows
        assert {r["domain_id"] for r in rows} == set(roles)
        generations = {}
        for role, handler in roles.items():
            rc, found = lab.ctl("handlers", "--target", role + "." + handler, "--view", "directory", "--json")
            assert rc == 0 and found["ok"], found
            row, = found["data"]["handlers"]
            generations[role] = row["instance_id"]
        return generations

    deadline = time.monotonic() + 8
    while True:
        rc, ready = lab.ctl("handlers", "--target", "firstobserver.subscribe", "--json")
        if rc == 0 and ready["data"]["count"] == 1:
            break
        assert time.monotonic() < deadline, ready
        time.sleep(.04)
    before = snapshot()
    assert set(before) == {*workers, "firstobserver"}, before
    stream = lab.root / "first-snapshots.jsonl"
    assert not stream.exists()
    response = require(lab.call("firstobserver.subscribe", "Subscribe", {}), "completed")
    assert response["data"] == {"subscribed": True}
    deadline = time.monotonic() + 8
    while not stream.exists() or b"\n" not in stream.read_bytes():
        assert time.monotonic() < deadline, "missing first subscription snapshot"
        time.sleep(.04)
    first = jsonl(stream)[0]
    states = first["domains"]
    runtime = json.loads((lab.root / "before-runtime.json").read_bytes())
    expected = {r["domain_id"]: (r["instance_id"], r["status"].lower()) for r in runtime["domains"]}
    actual = {r["domain_id"]: (r["generation"], r["status"].lower()) for r in states}
    assert first["stream_id"] and len(states) == len(actual)
    assert len(expected) == runtime["count"] and actual == expected, (first, runtime)
    assert {key: expected[key] for key in before} == {key: (v, "active") for key, v in before.items()}
    assert snapshot() == before
    ids = []
    for role in workers:
        reply = require(lab.echo(role, target=role + ".echo"), "completed")
        assert reply["data"] == {"id": role, "role": role, "generation": "existing"}
        ids.append(reply["message_id"])
    assert [r["message_id"] for r in executions(lab.root)] == ids
    for role, mid in zip(workers, ids):
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            (role + ".echo", "completed")]
    return {"domains": len(states), "revision": first["revision"], "business_calls": len(ids)}
