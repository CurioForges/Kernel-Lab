"""Compare staggered ordinary traffic samples with an independent durable ledger."""
import sys
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.cases.observer_instance_counter_deltas import wait_for
from scenarios.common import require

CASE = {
    "id": "observer_staggered_counter_samples",
    "title": "Staggered observer samples reconcile with independently completed work",
    "families": ["H12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py",
                "domains/python/observer_counter_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/observer_instance_counter_deltas.py"],
}


def run(lab):
    lab.attach("worker0")
    script = Path(__file__).resolve().parents[2] / "domains/python/observer_counter_probe.py"
    spec = lab.root / "counterprobe.json"
    lab.save(spec, {"domain_id": "counterprobe", "command": sys.executable,
                    "working_dir": str(lab.root), "args": [str(script)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add("counterprobe")
    wait_for((lab.root / "counter-subscribed").exists, "observer subscribed")

    expected = []

    def execute():
        label = f"staggered-{len(expected)}"
        reply = require(lab.echo(label), "completed")
        expected.append((label, reply["message_id"]))

    def checkpoint():
        path = lab.root / "counter-observations.jsonl"
        def find():
            if not path.exists():
                return None
            try:
                rows = jsonl(path)
            except ValueError:
                return None
            return next((row for row in rows if row["message_id"] == expected[-1][1]), None)
        return wait_for(find, expected[-1][0])

    execute()
    checkpoints = [checkpoint()]
    for count in (1, 3, 2, 4):
        for _ in range(count):
            execute()
        checkpoints.append(checkpoint())

    assert [(r["id"], r["message_id"]) for r in executions(lab.root)] == expected
    ids = [mid for _, mid in expected]
    assert len(set(ids)) == len(ids)
    assert sorted(query(lab.db, "SELECT message_id,status FROM audit WHERE target=?", ("worker0.echo",))) == sorted(
        (mid, "completed") for mid in ids)
    rows = jsonl(lab.root / "counter-observations.jsonl")
    assert [row["message_id"] for row in rows] == ids
    assert len({row["stats"]["kernel_instance"] for row in checkpoints}) == 1
    assert checkpoints[0]["stats"]["kernel_instance"]

    intervals = []
    for a, b in zip(checkpoints, checkpoints[1:]):
        count = ids.index(b["message_id"]) - ids.index(a["message_id"])
        x, y = a["stats"], b["stats"]
        assert a["received_ns"] < b["received_ns"]
        assert y["sent_total"] - x["sent_total"] == count, (x, y)
        assert y["terminal_total"] - x["terminal_total"] == count, (x, y)
        assert y["emitted_total"] >= x["emitted_total"]
        assert y["dropped_total"] == x["dropped_total"]
        intervals.append({"first": a["message_id"], "last": b["message_id"], "durable_executions": count})
    assert [v["durable_executions"] for v in intervals] == [1, 3, 2, 4]
    return {"intervals": intervals, "durable_terminals": len(ids), "simultaneous_snapshot_asserted": False}
