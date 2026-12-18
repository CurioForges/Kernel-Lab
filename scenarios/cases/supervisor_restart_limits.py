"""Check native restart delay and finite retry limit against process lifetimes."""
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl
from scenarios.common import require
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id": "supervisor_restart_limits", "title": "Crash-loop supervision honors disabled restart, cooldown and retry budget",
    "families": ["J10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/restart_limit_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/common.py", "domains/python/one_way_peer_probe.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    lab.attach("worker0")
    witness = Path(__file__).resolve().parents[2] / "domains/python/restart_limit_probe.py"
    delay_ms = 700

    def attach(name, auto):
        path = lab.root / (name + "-restart.json")
        lab.save(path, {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(witness), name], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": auto,
                        "max_restarts": 2, "restart_delay_ms": delay_ms})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"fixture {name} could not be attached: {reply}")
        lab.names.add(name)

    attach("noloop", False)
    attach("boundedloop", True)

    def events(name):
        try:
            return jsonl(lab.root / (name + "-lifetimes.jsonl"))
        except ValueError:  # concurrent final line
            return []

    def list_domains():
        rc, reply = lab.ctl("list")
        if rc:
            raise RuntimeError("supervisor list did not reply")
        return {x["domain_id"]: x for x in reply["data"]["domains"]}

    seen = {}
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        now = list_domains()
        if len(events("noloop")) >= 2 and len(events("boundedloop")) >= 6 and all(
            now.get(r, {}).get("pid") is None for r in ("noloop", "boundedloop")
        ):
            seen = now
            break
        time.sleep(.1)
    if not seen:
        raise RuntimeError("failed to observe bounded crash-loop end")
    assert seen["boundedloop"]["restarts"] == 3 and seen["noloop"]["restarts"] == 0, seen
    disabled = events("noloop")
    bounded = events("boundedloop")
    assert [r["phase"] for r in disabled] == ["started", "exit_requested"], disabled
    assert [r["phase"] for r in bounded] == ["started", "exit_requested"] * 3, bounded
    assert len({r["pid"] for r in bounded}) == 3
    assert all(a["pid"] == b["pid"] for a, b in zip(bounded[::2], bounded[1::2], strict=True))
    intervals = [(b["ns"] - a["ns"]) / 1e6 for a, b in zip(bounded[1::2][:-1], bounded[2::2], strict=True)]
    assert all(ms >= delay_ms - 10 for ms in intervals), intervals
    # Stay past two nominal intervals to catch a fourth start that a count snapshot could miss.
    end = time.monotonic() + 2 * delay_ms / 1000
    while time.monotonic() < end:
        require(lab.echo("unrelated-witness"), "completed")
        assert events("boundedloop") == bounded and events("noloop") == disabled
        time.sleep(.16)
    final = list_domains()
    for role in ("noloop", "boundedloop"):
        assert final[role]["pid"] is None and final[role]["status"] != "active", final
    # The same documented peer command used by the normal SDK lifecycle case.
    controller = lab.root / "restart-stop-controller.json"
    lab.save(controller, {"domain_id": "labcontroller", "command": sys.executable, "working_dir": str(lab.root),
                         "args": [str(witness.with_name("one_way_peer_probe.py"))],
                         "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(controller))
    assert rc == 0, reply
    lab.names.add("labcontroller")
    deadline = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", "labcontroller.manage", "--json")[1].get("data", {}).get("count"):
        assert time.monotonic() < deadline, "controller did not become ready"
        time.sleep(.04)

    rc, reply = lab.ctl("detach", "worker0")
    assert rc == 0 and reply["ok"], reply
    lab.names.remove("worker0")
    delay_ms = 4500
    attach("worker0", True)
    deadline = time.monotonic() + 8
    while True:
        pending = list_domains()["worker0"]
        elapsed = events("worker0")
        if pending["status"] == "faulted" and pending["pid"] is None and pending["restarts"] == 1 and len(elapsed) == 2:
            break
        assert time.monotonic() < deadline, (pending, elapsed)
        time.sleep(.035)
    assert [v["phase"] for v in elapsed] == ["started", "exit_requested"]
    assert elapsed[0]["pid"] == elapsed[1]["pid"]
    assert not has_running_pid(elapsed[0]["pid"])
    require(lab.call("worker0.health", "Health", {}), "target_invalid")
    answer = require(lab.call("labcontroller.manage", "ManagePeer", {"operation": "StopDomain"}), "completed")["data"]
    stopped_at_ns = time.monotonic_ns()
    assert 0 < stopped_at_ns - elapsed[-1]["ns"] < delay_ms * 1_000_000
    assert answer["status"] == "completed" and answer["details"] == {
        "domain_id": "worker0", "status": "stopped", "was_running": False}, answer

    # Whole delay plus margin after the acknowledged stop, not only an immediate snapshot.
    deadline = time.monotonic() + .001 * delay_ms + .7
    count = 0
    while True:
        state = list_domains()
        assert state["worker0"] == {"domain_id": "worker0", "status": "stopped", "pid": None, "restarts": 1}, state
        assert state["labcontroller"]["status"] == "active", state
        assert events("worker0") == elapsed
        count += 1
        if time.monotonic() >= deadline:
            break
        time.sleep(.18)
    require(lab.call("worker0.health", "Health", {}), "target_invalid")
    lab.save(lab.root / "stop-during-wait.json",
             {"pending": pending, "stop_reply": answer, "stop_ack_ns": stopped_at_ns,
              "observed_until_ns": time.monotonic_ns(), "checks": count})

    return {"configured_restarts": 2, "allowed_restart_processes": 2,
            "disabled_restart_processes": 0, "minimum_delay_configured_ms": delay_ms,
            "observed_intervals_ms": [round(v, 1) for v in intervals],
            "public_counter_includes_denied_attempt": True,
            "stop_during_wait": {"delay_ms": delay_ms, "checks": count, "replacement_pids": 0}}
