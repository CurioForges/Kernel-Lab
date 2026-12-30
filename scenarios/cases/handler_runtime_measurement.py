"""Distinguish fixture handler service time from separately timed public calls."""
import json
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.recovery_fixture import state

CASE = {"id": "handler_runtime_measurement", "title": "Independent handler execution and caller clocks",
        "families": ["E07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/handler_timing_probe.py",
                    "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py",
                    "scenarios/cases/rolling_generation_contracts.py", "scenarios/recovery_fixture.py"]}


def run(lab):
    spec = lab.root / "timed.json"
    lab.save(spec, {"domain_id": "timed", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/handler_timing_probe.py"),
                             str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("timed")
    wait_for(lambda: lab.ctl("handlers", "--target", "timed.work", "--json")[1]["data"]["count"] == 1,
             "timed handler ready")
    lab.attach("worker0", "initial")
    durations = []
    def check(receipt, label, caller_ns):
        mid = receipt["message_id"]
        assert receipt["status"] == "completed" and receipt["data"] == {"label": label}
        entry, end = [r for r in jsonl(lab.root / "handler-timing.jsonl") if r["message_id"] == mid]
        assert entry["stage"] == "entry" and end["stage"] == "return" and entry["label"] == end["label"] == label
        elapsed = end["monotonic_ns"] - entry["monotonic_ns"]
        assert 0 <= elapsed <= caller_ns
        audit = state(lab.db, mid)
        assert audit == {"live": [], "audit": [("completed", json.dumps(receipt["data"], separators=(",", ":")))], "outbox": []}, audit
        durations.append({"label": label, "message_id": mid, "handler_ns": elapsed, "caller_ns": caller_ns})
    start = time.monotonic_ns()
    base = require(lab.cli(*lab.call_args("timed.work", "Work", {"label": "baseline", "held": False})), "completed")
    check(base, "baseline", time.monotonic_ns() - start)
    gate = lab.root / "release-timed"
    outfile = lab.root / "held-receipt.json"
    with outfile.open("wb") as out:
        start = time.monotonic_ns()
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args("timed.work", "Work", {"label": "held", "held": True})],
                             cwd=lab.root, env=lab.env, stdout=out, stderr=out)
        try:
            entry = wait_for(lambda: next((r for r in jsonl(lab.root / "handler-timing.jsonl")
                                           if r["label"] == "held" and r["stage"] == "entry"), None), "entered")
            mid = entry["message_id"]
            wait_for(lambda: [r[0] for r in state(lab.db, mid)["live"]] == ["started"], "held started")
            start_hold = time.monotonic_ns()
            peer_start = time.monotonic_ns()
            peer = require(lab.cli(*lab.call_args("worker0.echo", "Echo", {"id": "during", "mode": "echo"}), timeout=3),
                           "completed")
            peer_ns = time.monotonic_ns() - peer_start
            assert peer["data"] == {"id": "during", "role": "worker0", "generation": "initial"}
            assert not gate.exists() and p.poll() is None and [r[0] for r in state(lab.db, mid)["live"]] == ["started"]
            assert not any(r["label"] == "held" and r["stage"] == "return" for r in jsonl(lab.root / "handler-timing.jsonl"))
            remaining = .5 - (time.monotonic_ns() - start_hold) / 1e9
            if remaining > 0:
                time.sleep(remaining)
            hold_ns = time.monotonic_ns() - start_hold
            gate.touch(exist_ok=False)
            assert p.wait(timeout=5) == 0
            caller_ns = time.monotonic_ns() - start
        finally:
            if not gate.exists():
                gate.touch()
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
    held = json.loads(outfile.read_text(encoding="utf-8"))
    check(held, "held", caller_ns)
    assert held["message_id"] == mid and hold_ns >= 500_000_000
    assert durations[1]["handler_ns"] >= hold_ns and durations[1]["handler_ns"] > durations[0]["handler_ns"]
    peer_audit = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (peer["message_id"],))
    assert len(peer_audit) == 1 and peer_audit[0][0] == "completed" and json.loads(peer_audit[0][1]) == peer["data"]
    assert len(jsonl(lab.root / "worker0-executions.jsonl")) == 1
    proof = {"measurements": durations, "gate_hold_ns": hold_ns, "peer_caller_ns": peer_ns,
             "peer": peer, "baseline": base, "held": held,
             "scope": "handler entry to pre-return marker; CLI elapsed includes process and transport; no dispatch latency or SLA"}
    lab.save(lab.root / "timing-proof.json", proof)
    return proof
