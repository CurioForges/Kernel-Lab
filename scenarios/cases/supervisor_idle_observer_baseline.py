"""Compare the subscribed live domain projection to its pre-cycle idle baseline."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "supervisor_idle_observer_baseline",
    "title": "Live observer domain entries return to baseline after each mixed cycle",
    "families": ["J14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py",
                "domains/python/observer_initial_probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker1", "sentinel")
    spec = lab.root / "observer.json"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/observer_initial_probe.py"
    lab.save(spec, {"domain_id": "firstobserver", "command": sys.executable,
                   "working_dir": str(lab.root), "args": [str(fixture)],
                   "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("firstobserver")
    wait_for(lambda: lab.ctl("handlers", "--target", "firstobserver.subscribe", "--json")[1]
             .get("data", {}).get("count") == 1, "observer ready")
    require(lab.call("firstobserver.subscribe", "Subscribe", {}), "completed")
    stream_path = lab.root / "first-snapshots.jsonl"

    def frames():
        if not stream_path.exists():
            return []
        # Ignore a partial tail while the independent observer is writing.
        return [json.loads(line) for line in stream_path.read_bytes().split(b"\n")[:-1]]

    def projection(frame):
        rows = frame["domains"]
        values = {r["domain_id"]: [r["generation"], r["status"]] for r in rows}
        assert len(values) == len(rows), frame
        return values

    def current(predicate, label):
        def read():
            rows = frames()
            return rows[-1] if rows and predicate(rows[-1], projection(rows[-1])) else None
        return wait_for(read, label)

    initial = current(lambda _, state: "worker1" in state and "firstobserver" in state, "initial snapshot")
    baseline = projection(initial)
    assert "worker0" not in baseline and all(baseline[role][1] == "active"
                                           for role in ("worker1", "firstobserver"))
    stream = initial["stream_id"]
    assert stream

    def control():
        rc, reply = lab.ctl("snapshot")
        assert rc == 0 and reply["ok"], reply
        return {"domains": reply["data"]["domains"], "routes": reply["data"]["routes"]}

    control_baseline = control()
    assert {row["domain_id"] for row in control_baseline["domains"]} == {"worker1", "firstobserver"}
    requests = []

    def call(label, role, generation):
        reply = require(lab.echo(label, target=role + ".echo"), "completed")
        assert reply["data"] == {"id": label, "role": role, "generation": generation}
        requests.append((label, role, generation, reply["message_id"]))

    call("sentinel-before", "worker1", "sentinel")
    idle = initial
    records = []
    for i, candidate in enumerate(("new", "fail") * 4):
        rc, attached = lab.attach("worker0")
        assert rc == 0
        original = attached["data"]["pid"]
        active = current(lambda f, s: f["revision"] > idle["revision"] and
                         s.get("worker0", [None, None])[1] == "active", "worker active")
        call(f"old-{i}", "worker0", "old")
        rc, updated = lab.attach("worker0", candidate, update=True)
        if candidate == "new":
            assert rc == 0 and updated["data"]["new_pid"] != original, updated
            active = current(lambda f, s: s.get("worker0") == [updated["data"]["instance_id"], "active"],
                             "replacement active")
            pids = [original, updated["data"]["new_pid"]]
        else:
            assert rc != 0 and updated["error"] == "update_failed", updated
            pids = [original]
        call(f"active-{i}", "worker0", "new" if candidate == "new" else "old")
        rc, detached = lab.ctl("detach", "worker0")
        assert rc == 0 and detached["ok"], detached
        lab.names.remove("worker0")
        idle = current(lambda f, s: f["revision"] > active["revision"] and "worker0" not in s,
                       "post-detach idle snapshot")
        assert idle["stream_id"] == stream and projection(idle) == baseline, idle
        assert control() == control_baseline
        until = time.monotonic() + 5
        while any(map(has_running_pid, pids)) and time.monotonic() < until:
            time.sleep(.03)
        assert not any(map(has_running_pid, pids)), pids
        records.append({"cycle": i, "candidate": candidate, "active_revision": active["revision"],
                        "idle_revision": idle["revision"], "tracked_pids": pids})

    call("sentinel-after", "worker1", "sentinel")
    assert sorted((r["id"], r["role"], r["generation"], r["message_id"])
                  for r in executions(lab.root)) == sorted(requests)
    rows = query(lab.db, "SELECT target,message_id,status FROM audit WHERE target IN (?,?)",
                 ("worker0.echo", "worker1.echo"))
    assert sorted(rows) == sorted((role + ".echo", mid, "completed") for _, role, _, mid in requests)
    assert all(f["stream_id"] == stream for f in frames())
    lab.save(lab.root / "idle-observer.json", {"baseline": baseline, "initial_revision": initial["revision"],
                                             "stream_id": stream, "cycles": records})
    return {"rounds": len(records), "idle_mirror_baseline_matches": len(records),
            "business_calls": len(requests), "history_retention_tested": False}

