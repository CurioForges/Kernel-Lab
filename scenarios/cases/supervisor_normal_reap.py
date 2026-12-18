"""Normal same-name reuse after detach without relying on a process-exit polling loop."""
import sys
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "supervisor_normal_reap",
    "title": "Successful detach retires the old process before immediate same-name attach",
    "families": ["J08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    _, sibling = lab.attach("worker1", "sibling")
    _, origin = lab.attach("worker0", "original")
    sibling_pid, old_pid = sibling["data"]["pid"], origin["data"]["pid"]
    assert old_pid != sibling_pid and has_running_pid(old_pid) and has_running_pid(sibling_pid)

    def route(name):
        rc, reply = lab.ctl("handlers", "--target", name + ".echo", "--json")
        assert rc == 0 and reply["ok"], reply
        entry, = reply["data"]["handlers"]
        return entry

    control = route("worker1")
    prior = route("worker0")
    calls = []

    def call(name, label, generation):
        reply = require(lab.echo(label, target=name + ".echo"), "completed")
        assert reply["data"] == {"id": label, "role": name, "generation": generation}
        mid = reply["message_id"]
        assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,)) == [("completed",)]
        calls.append(mid)

    call("worker0", "original", "original")
    call("worker1", "sibling-before", "sibling")
    rc, reply = lab.ctl("detach", "worker0")
    assert rc == 0 and reply["ok"], reply
    lab.names.remove("worker0")
    assert not has_running_pid(old_pid), "detach returned while the original native process was live"
    proc_entry = sys.platform != "win32" and Path(f"/proc/{old_pid}").exists()
    if sys.platform != "win32":
        assert not proc_entry, "original Linux PID still has a /proc entry after detach"
    _, attached = lab.attach("worker0", "replacement")
    new_pid = attached["data"]["pid"]
    assert len({old_pid, new_pid, sibling_pid}) == 3
    assert has_running_pid(new_pid) and has_running_pid(sibling_pid)
    current = route("worker0")
    assert current["instance_id"] != prior["instance_id"] and route("worker1") == control
    call("worker0", "replacement", "replacement")
    call("worker1", "sibling-after", "sibling")
    assert sorted(r["message_id"] for r in executions(lab.root)) == sorted(calls)
    lab.save(lab.root / "normal-reap.json", {"old_pid": old_pid, "new_pid": new_pid,
        "sibling_pid": sibling_pid, "original_instance": prior["instance_id"],
        "successor_instance": current["instance_id"], "sibling_instance": control["instance_id"],
        "old_process_not_running_at_detach_return": True,
        "linux_proc_entry_absent_at_detach_return": None if sys.platform == "win32" else not proc_entry,
        "calls": calls})
    return {"normal_detach": True, "immediate_attach": True, "unrelated_route_unchanged": True,
            "os_wait_errors_injected": False}

