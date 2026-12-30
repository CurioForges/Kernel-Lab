"""Reconcile aggregate counter samples after two small overlapping normal calls."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.cases.observer_instance_counter_deltas import wait_for
from scenarios.common import require

CASE = {
    "id": "observer_concurrent_counter_samples",
    "title": "Repeated checkpoints reconcile two overlapping ordinary business calls",
    "families": ["H12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/observer_concurrent_worker.py",
                "domains/python/observer_counter_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/observer_instance_counter_deltas.py"],
}

def run(lab):
    scripts = Path(__file__).resolve().parents[2] / "domains/python"
    def attach(role, script, args=()):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(scripts / script), *args], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)

    for role in ("worker0", "worker1"):
        attach(role, "observer_concurrent_worker.py", (role,))
    attach("counterprobe", "observer_counter_probe.py")
    wait_for((lab.root / "counter-subscribed").exists, "observer subscribed")
    expected = {}
    def execute(ident, role="worker0", mode="echo"):
        receipt = require(lab.echo(ident, mode, role + ".echo"), "completed")
        assert receipt["data"] == {"id": ident, "role": role, "generation": "fixed"}, receipt
        return receipt["message_id"]

    def checkpoint(ident):
        mid = execute(ident)
        expected[ident] = mid
        def find():
            try:
                return next((r for r in jsonl(lab.root / "counter-observations.jsonl")
                             if r["message_id"] == mid), None)
            except ValueError:
                return None
        return wait_for(find, ident)

    prior = checkpoint("baseline")
    intervals = []
    for i in range(2):
        pair = "pair" + str(i)
        ids = [pair + "-" + role for role in ("worker0", "worker1")]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(execute, label, role, "gate")
                       for label, role in zip(ids, ("worker0", "worker1"))]
            wait_for(lambda: all((lab.root / (label + ".entered")).is_file() for label in ids),
                     "both ordinary workers entered")
            assert not any(f.done() for f in futures)
            assert not any(r["id"] in ids for r in executions(lab.root))
            (lab.root / (pair + ".release")).touch()
            for label, f in zip(ids, futures):
                expected[label] = f.result(timeout=15)
        current = checkpoint("checkpoint" + str(i))
        records = {r["id"]: r for r in executions(lab.root)}
        two = [records[label] for label in ids]
        assert max(r["entered_ns"] for r in two) < min(r["finished_ns"] for r in two), two
        a, b = prior["stats"], current["stats"]
        assert a["kernel_instance"] and a["kernel_instance"] == b["kernel_instance"]
        assert b["sent_total"] - a["sent_total"] == 3, (a, b)
        assert b["terminal_total"] - a["terminal_total"] == 3, (a, b)
        assert b["emitted_total"] >= a["emitted_total"] and b["dropped_total"] == a["dropped_total"]
        intervals.append({"first": prior["message_id"], "last": current["message_id"],
                          "overlap_ns": min(r["finished_ns"] for r in two) - max(r["entered_ns"] for r in two),
                          "durable_executions": 3})
        prior = current

    rows = executions(lab.root)
    assert len(rows) == len(expected) == 7
    assert {r["id"]: r["message_id"] for r in rows} == expected
    assert len(set(expected.values())) == 7
    assert sorted(query(lab.db, "SELECT message_id,status FROM audit WHERE target IN (?,?)",
                        ("worker0.echo", "worker1.echo"))) == sorted((mid, "completed") for mid in expected.values())
    return {"intervals": intervals, "count": len(rows), "simultaneous_snapshot_asserted": False}
