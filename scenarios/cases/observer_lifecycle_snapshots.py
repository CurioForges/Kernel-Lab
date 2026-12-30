"""Compare subscribed state snapshots with real routes and control lifecycle changes."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl
from scenarios.common import require
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id": "observer_lifecycle_snapshots", "title": "Observer snapshots follow registration, rollback, rolling update and detach",
    "families": ["H10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_lifecycle_probe.py",
                "domains/python/observer_query_probe.py", "oracles/ledger.py", "scenarios/common.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    spec = lab.root / "observer.json"
    lab.save(spec, {"domain_id": "witness", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/observer_lifecycle_probe.py")],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"witness attach failed: {reply}")
    lab.names.add("witness")

    sampler = lab.root / "runtime-sampler.json"
    lab.save(sampler, {"domain_id": "sampler", "command": sys.executable, "working_dir": str(lab.root),
                       "args": [str(Path(__file__).resolve().parents[2] / "domains/python/observer_query_probe.py")],
                       "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(sampler))
    if rc:
        raise RuntimeError(f"runtime sampler attach failed: {reply}")
    lab.names.add("sampler")

    def snapshots():
        try:
            return jsonl(lab.root / "lifecycle-snapshots.jsonl")
        except ValueError:
            return []

    def latest(predicate, label):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            rows = snapshots()
            if rows:
                row = rows[-1]
                states = {r["domain_id"]: r for r in row["domains"]}
                assert len(states) == len(row["domains"])
                if predicate(states):
                    return row, states
            time.sleep(.04)
        raise RuntimeError("required observer checkpoint missing: " + label)

    checkpoint_queries = []

    def corroborate(label, expected=None):
        caller = require(lab.call("sampler.query", "Query", {
            "runtime": True, "label": label, "params": {"domain_id": "worker0"},
        }), "completed")["data"]
        runtime = json.loads((lab.root / f"query-{label}.json").read_bytes())
        if expected is None:
            assert runtime["count"] == 0 and runtime["domains"] == []
            result = None
        else:
            row, = runtime["domains"]
            assert runtime["count"] == 1 and row["domain_id"] == "worker0"
            assert row["instance_id"] == expected["generation"] and row["status"].lower() == "active"
            pid = row["process"]["pid"]
            assert type(pid) is int and pid != caller["pid"] and has_running_pid(pid)
            assert "worker0.echo" in row["routes"]
            result = {"generation": row["instance_id"], "pid": pid}
        checkpoint_queries.append({"label": label, "state": result})
        return result

    empty, _ = latest(lambda domains: "worker0" not in domains, "subscriber before registration")
    corroborate("before_registration")
    require(lab.echo("unregistered"), "target_invalid")
    lab.attach("worker0")
    baseline = require(lab.echo("baseline"), "completed")
    assert baseline["data"]["generation"] == "old"

    begin, old = latest(lambda domains: domains.get("worker0", {}).get("status") == "active", "initial snapshot")
    generation = old["worker0"]["generation"]
    assert type(generation) is int and generation > 0
    registered = corroborate("after_registration", old["worker0"])
    failed_rc, _ = lab.attach("worker0", "fail", update=True)
    assert failed_rc != 0
    still = require(lab.echo("after-rollback"), "completed")
    assert still["data"]["generation"] == "old"
    lab.attach("worker1")
    barrier, unchanged = latest(lambda domains: domains.get("worker1", {}).get("status") == "active",
                                "independent registration after failed candidate")
    assert unchanged["worker0"]["generation"] == generation and unchanged["worker0"]["status"] == "active"
    assert corroborate("after_failed_roll", unchanged["worker0"]) == registered
    check_rollback = [r for r in snapshots() if begin["revision"] <= r["revision"] <= barrier["revision"]]
    assert check_rollback
    assert all(any(d["domain_id"] == "worker0" and d["generation"] == generation and d["status"] == "active"
                   for d in r["domains"]) for r in check_rollback)

    success_rc, update = lab.attach("worker0", "new", update=True)
    assert success_rc == 0
    actual = require(lab.echo("after-cutover"), "completed")
    assert actual["data"]["generation"] == "new"
    cut, current = latest(lambda domains: domains.get("worker0", {}).get("status") == "active"
                          and domains["worker0"]["generation"] > generation, "new active generation")
    new_generation = current["worker0"]["generation"]
    replaced = corroborate("after_successful_roll", current["worker0"])
    assert replaced["pid"] != registered["pid"]
    response = update["data"]
    assert (response["old_pid"], response["new_pid"], response["instance_id"]) == (
        registered["pid"], replaced["pid"], new_generation)
    # Additional independent state publishes a barrier after old generation has drained.
    lab.attach("worker2")
    drained, settled = latest(lambda domains: domains.get("worker2", {}).get("status") == "active", "after drain")
    assert settled["worker0"]["generation"] == new_generation
    deadline = time.monotonic() + 8
    while has_running_pid(registered["pid"]) and time.monotonic() < deadline:
        time.sleep(.04)
    assert not has_running_pid(registered["pid"]) and has_running_pid(replaced["pid"])
    assert lab.ctl("detach", "worker0")[0] == 0
    lab.names.remove("worker0")
    removed, remaining = latest(lambda domains: "worker0" not in domains, "detach reached subscriber")
    assert remaining["worker1"]["status"] == remaining["worker2"]["status"] == "active"
    require(lab.echo("after-detach"), "target_invalid")
    managed = {"witness", "sampler", "worker0", "worker1", "worker2"}

    def stream_projection(states):
        return {name: [r["generation"], r["status"].lower()] for name, r in states.items() if name in managed}

    # Compare only the shared state, not counters changed by sending the query itself.
    expected = stream_projection(remaining)
    assert set(expected) == {"witness", "sampler", "worker1", "worker2"}
    assert all(status == "active" for _, status in expected.values())
    queries = []
    for index in range(3):
        label = f"quiescent_runtime_{index}"
        caller = require(lab.call("sampler.query", "Query",
                                 {"runtime": True, "label": label, "params": {}}), "completed")["data"]
        runtime = json.loads((lab.root / f"query-{label}.json").read_bytes())
        domains = runtime["domains"]
        actual = {row["domain_id"]: [row["instance_id"], row["status"].lower()] for row in domains if row["domain_id"] in managed}
        assert len({r["domain_id"] for r in domains}) == len(domains) == runtime["count"]
        assert actual == expected, (actual, expected)
        by_domain = {row["domain_id"]: row for row in domains}
        assert by_domain["sampler"]["process"]["pid"] == caller["pid"]
        assert by_domain["witness"]["process"]["pid"] != caller["pid"]
        queries.append({"label": label, "message_id": caller["id"], "caller_pid": caller["pid"]})
    assert len({r["message_id"] for r in queries}) == len(queries)
    after, final = latest(lambda domains: stream_projection(domains) == expected, "quiescent agreement")
    assert after["revision"] == removed["revision"] and after["stream_id"] == removed["stream_id"]

    rows = snapshots()
    assert len({r["stream_id"] for r in rows}) == 1 and bool(begin["stream_id"])
    assert empty["revision"] < begin["revision"] < barrier["revision"] < cut["revision"] < drained["revision"] < removed["revision"]
    assert [r["revision"] for r in rows] == sorted(r["revision"] for r in rows)
    assert all(d["generation"] == new_generation for r in rows if r["revision"] >= cut["revision"]
               for d in r["domains"] if d["domain_id"] == "worker0")
    return {"stream_unchanged": True, "initial_generation": generation, "new_generation": new_generation,
            "failed_candidate_unchanged": True, "terminal_detach_visible": True, "snapshots": len(rows),
            "transition_revisions": [r["revision"] for r in (empty, begin, barrier, cut)],
            "transition_stream": cut["stream_id"], "transition_queries": checkpoint_queries,
            "quiescent_revision": removed["revision"], "quiescent_projection": expected, "runtime_queries": queries}
