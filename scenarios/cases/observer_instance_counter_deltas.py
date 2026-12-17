"""Compare per-instance counter deltas with separately executed business IDs."""
import sys
import time
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.common import require

CASE = {
    "id": "observer_instance_counter_deltas", "title": "Counter rates use independent same-instance deltas and reset on host replacement",
    "families": ["H12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/observer_counter_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def wait_for(predicate, label):
    end = time.monotonic() + 8
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(.03)
    raise RuntimeError("observation checkpoint missing: " + label)


def run(lab):
    witness = lab.root / "counter-subscribed"

    def attach_witness():
        path = lab.root / "counterprobe.json"
        script = Path(__file__).resolve().parents[2] / "domains/python/observer_counter_probe.py"
        lab.save(path, {"domain_id": "counterprobe", "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"counter fixture attach failed: {reply}")
        lab.names.add("counterprobe")
        wait_for(witness.exists, "counterprobe subscribed")

    labels = []

    def sample(label):
        receipt = require(lab.echo(label), "completed")
        labels.append((label, receipt["message_id"]))
        def current():
            try:
                rows = jsonl(lab.root / "counter-observations.jsonl")
            except ValueError:
                return None
            return next((r for r in rows if r["message_id"] == receipt["message_id"]), None)
        return wait_for(current, label)

    def interval(a, b):
        x, y = a["stats"], b["stats"]
        assert x["kernel_instance"] and x["kernel_instance"] == y["kernel_instance"], (x, y)
        assert y["sent_total"] - x["sent_total"] == 1 and y["terminal_total"] - x["terminal_total"] == 1, (x, y)
        assert y["emitted_total"] - x["emitted_total"] > 1, (x, y)
        assert y["dropped_total"] >= x["dropped_total"] >= 0, (x, y)
        delta_ns = b["received_ns"] - a["received_ns"]
        assert delta_ns > 0
        # Receipt arrival provides a sampling interval, not a throughput benchmark.
        return {"sent_delta": 1, "terminal_delta": 1, "sample_interval_ns": delta_ns,
                "sampled_sent_per_second": 1e9 / delta_ns}

    lab.attach("worker0")
    attach_witness()
    first = [sample(f"first-{i}") for i in range(5)]
    intervals = [interval(a, b) for a, b in zip(first, first[1:])]
    lab.close()
    witness.unlink()
    lab.start()
    lab.attach("worker0", "replacement")
    attach_witness()
    new = [sample(f"replacement-{i}") for i in range(3)]
    assert new[0]["stats"]["kernel_instance"] != first[0]["stats"]["kernel_instance"]
    assert new[0]["stats"]["sent_total"] < first[-1]["stats"]["sent_total"], "counters did not reset with instance"
    second_intervals = [interval(a, b) for a, b in zip(new, new[1:])]
    assert [(r["id"], r["message_id"]) for r in executions(lab.root)] == labels
    assert all(query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,)) == [("completed",)]
               for _, mid in labels)
    return {"first_instance_intervals": intervals, "second_instance_intervals": second_intervals,
            "different_kernel_instance": True, "old_durable_audit_preserved": True,
            "observation_loss_forced": False}
