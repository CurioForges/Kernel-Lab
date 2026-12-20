"""Compare full SDK directory with live Observer across a gated startup rejection."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import executions, jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "rolling_rejected_visibility", "title": "Rejected candidate never replaces the public route or contract",
    "families": ["J02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/rolling_endpoint_probe.py",
                "domains/python/discovery_client.py", "domains/python/observer_lifecycle_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    lab.attach("worker0")
    def active():
        rc, result = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and result["data"]["count"] == 1, result
        row, = result["data"]["handlers"]
        assert row["status"] == "active"
        return row["instance_id"]

    def attach(role, name, args=()):
        fixture = Path(__file__).resolve().parents[2] / "domains/python" / name
        spec = lab.root / (role + "-witness.json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), *args], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        handler = {"witness": "ready", "discovery": "inspect"}[role]
        end = time.monotonic() + 6
        while time.monotonic() < end:
            _, listing = lab.ctl("handlers", "--target", role + "." + handler, "--json")
            if listing.get("data", {}).get("count") == 1:
                return
            time.sleep(.025)
        raise AssertionError("fixture not ready: " + role)

    attach("witness", "observer_lifecycle_probe.py")
    attach("discovery", "discovery_client.py", ("discovery",))
    require(lab.call("witness.ready", "Ready", {}), "completed")

    def directory(label):
        entries = []
        for inactive in (False, True):
            reply = require(lab.call("discovery.inspect", "Inspect", {
                "view": "full", "scope": "business", "target": "worker0.echo",
                "include_inactive": inactive,
            }), "completed")
            result = reply["data"]["data"]
            assert result["routes"] == ["worker0.echo"] and result["count"] == 1, result
            row, = result["handlers"]
            assert row["status"] == "active", row
            entries.append(row)
        assert entries[0] == entries[1], entries
        lab.save(lab.root / ("directory-" + label + ".json"), entries)
        return entries[0]

    def snapshot(predicate):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            rows = jsonl(lab.root / "lifecycle-snapshots.jsonl")
            if rows and predicate(rows[-1]["domains"]):
                return rows[-1]
            time.sleep(.02)
        raise AssertionError("observer checkpoint missing")

    old = active()
    baseline = directory("before")
    assert baseline["instance_id"] == old
    initial = snapshot(lambda domains: any(d["domain_id"] == "worker0" and d["generation"] == old for d in domains))
    before = require(lab.echo("before-endpoint-reject"), "completed")
    spec = lab.root / "endpoint-candidate.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/rolling_endpoint_probe.py"
    lab.save(spec, {"domain_id": "worker0", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    marker = lab.root / "rejected-endpoint.json"
    gate = lab.root / "reject-endpoint"
    command = [str(lab.args.kernel), "control", "update", "worker0", "--spec", str(spec), "--pipe", lab.pipe]
    with (lab.root / "endpoint-update.json").open("wb") as out, (lab.root / "endpoint-update.err").open("wb") as err:
        client = subprocess.Popen(command, cwd=lab.root, env=lab.env, stdout=out, stderr=err,
                                  **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
        try:
            until = time.monotonic() + 5
            while not marker.exists() and client.poll() is None and time.monotonic() < until:
                time.sleep(.02)
            assert marker.is_file() and client.poll() is None
            target = json.loads(marker.read_bytes())
            pid, port = target["pid"], target["port"]
            assert has_running_pid(pid) and not gate.exists()
            assert directory("held") == baseline
            during = require(lab.echo("held-endpoint-reject"), "completed")
            assert client.poll() is None and has_running_pid(pid) and not gate.exists()
            lab.save(lab.root / "visibility-held.json", {"candidate_pid": pid, "instance": old,
                                                         "message_id": during["message_id"], "gate_open": False})
            gate.touch(exist_ok=False)
            assert client.wait(timeout=8) != 0
        finally:
            if client.poll() is None:
                gate.touch(exist_ok=True)
                client.kill()
                client.wait(timeout=5)
    rejected = json.loads((lab.root / "endpoint-update.json").read_bytes())
    assert rejected["error"] == "update_failed" and f"pid={pid}," in rejected["message"], rejected
    assert "test endpoint candidate refused startup" in rejected["message"], rejected
    until = time.monotonic() + 5
    while has_running_pid(pid) and time.monotonic() < until:
        time.sleep(.02)
    assert not has_running_pid(pid)
    assert active() == old and directory("after") == baseline
    after = require(lab.echo("after-endpoint-reject"), "completed")
    lab.attach("worker1")  # Real independent lifecycle event marks the end of the checked window.
    barrier = snapshot(lambda rows: any(d["domain_id"] == "worker1" and d["status"] == "active" for d in rows))
    rows = [r for r in jsonl(lab.root / "lifecycle-snapshots.jsonl")
            if initial["revision"] <= r["revision"] <= barrier["revision"]]
    assert initial["revision"] < barrier["revision"] and len(rows) >= 2
    assert {r["stream_id"] for r in rows} == {initial["stream_id"]}
    for r in rows:
        states = [(d["generation"], d["status"]) for d in r["domains"] if d["domain_id"] == "worker0"]
        assert states == [(old, "active")], r
    rc, accepted = lab.attach("worker0", "replacement", update=True)
    assert rc == 0, accepted
    new = active()
    assert new != old and directory("control")["instance_id"] == new
    control = snapshot(lambda ds: any(d["domain_id"] == "worker0" and d["generation"] == new
                                      and d["status"] == "active" for d in ds))
    assert control["revision"] > barrier["revision"] and control["stream_id"] == initial["stream_id"]
    final = require(lab.echo("control-replacement"), "completed")
    expected = [(r["message_id"], g) for r, g in [(before, "old"), (during, "old"),
                                                 (after, "old"), (final, "replacement")]]
    assert [(r["message_id"], r["data"]["generation"]) for r in (before, during, after, final)] == expected
    assert [(r["message_id"], r["generation"]) for r in executions(lab.root)] == expected
    for mid, _ in expected:
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [("worker0.echo", "completed")]
    return {"candidate_pid": pid, "old": old, "new": new, "snapshots": len(rows),
            "revisions": [initial["revision"], barrier["revision"], control["revision"]]}
