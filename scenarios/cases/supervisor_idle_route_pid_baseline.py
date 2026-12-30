"""Compare idle route and process state to an independent native baseline."""
import time

from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "supervisor_idle_route_pid_baseline",
    "title": "Idle route and process state returns to the pre-cycle baseline",
    "families": ["J14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py", "scenarios/common.py"],
}


def run(lab):
    kernel_pid = lab.p.pid
    rc, attached = lab.attach("worker1", "sentinel")
    assert rc == 0
    keeper_pid = attached["data"]["pid"]

    def view():
        rc, response = lab.ctl("snapshot")
        assert rc == 0 and response["ok"], response
        data = response["data"]
        return {"domains": data["domains"], "routes": data["routes"]}

    baseline = view()
    assert [d["domain_id"] for d in baseline["domains"]] == ["worker1"]
    assert "worker1.echo" in baseline["routes"] and baseline["domains"][0]["pid"] == keeper_pid
    assert has_running_pid(kernel_pid) and has_running_pid(keeper_pid)
    rows = []
    replies = []

    def check_call(ident, role, generation):
        reply = require(lab.echo(ident, target=role + ".echo"), "completed")
        assert reply["data"] == {"id": ident, "role": role, "generation": generation}
        replies.append((role, generation, ident, reply["message_id"]))

    check_call("keeper-before", "worker1", "sentinel")
    for i in range(20):
        rc, first = lab.attach("worker0")
        assert rc == 0
        first_pid = first["data"]["pid"]
        assert first_pid not in {kernel_pid, keeper_pid} and has_running_pid(first_pid)
        check_call(f"old-{i}", "worker0", "old")
        rc, updated = lab.attach("worker0", "new" if i % 2 == 0 else "fail", update=True)
        active = view()
        w, = [d for d in active["domains"] if d["domain_id"] == "worker0"]
        final_pid = w["pid"]
        assert "worker0.echo" in active["routes"] and has_running_pid(final_pid)
        if i % 2 == 0:
            assert rc == 0 and updated["ok"] and final_pid != first_pid
        else:
            assert rc != 0 and updated["error"] == "update_failed" and final_pid == first_pid
        check_call(f"active-{i}", "worker0", "new" if i % 2 == 0 else "old")
        rc, detached = lab.ctl("detach", "worker0")
        assert rc == 0 and detached["ok"], detached
        lab.names.remove("worker0")
        start = time.monotonic_ns()
        while True:
            alive = {pid: has_running_pid(pid) for pid in sorted({first_pid, final_pid})}
            if not any(alive.values()) or time.monotonic_ns() - start >= 5_000_000_000:
                break
            time.sleep(.025)
        took_ms = (time.monotonic_ns() - start) / 1e6
        idle = view()
        assert idle == baseline and not any(alive.values()), (i, idle, alive)
        assert has_running_pid(kernel_pid) and has_running_pid(keeper_pid)
        rows.append({"round": i, "active_pid": final_pid, "initial_pid": first_pid,
                     "native_pid_alive_after_drain": alive, "observed_wait_ms": took_ms, "idle": idle})
    check_call("keeper-after", "worker1", "sentinel")
    assert sorted((r["role"], r["generation"], r["id"], r["message_id"]) for r in executions(lab.root)) == sorted(replies)
    assert sorted(query(lab.db, "SELECT target,message_id,status FROM audit WHERE target IN (?,?)",
                        ("worker1.echo", "worker0.echo"))) == sorted(
        (role + ".echo", mid, "completed") for role, _, _, mid in replies)
    lab.save(lab.root / "idle-baseline.json", {"baseline": baseline, "kernel_pid": kernel_pid,
                                            "keeper_pid": keeper_pid, "rounds": rows})
    return {"rounds": len(rows), "successful_updates": 10, "rejected_updates": 10,
            "idle_route_baseline_matches": len(rows), "observed_pid_exit_max_wait_ms": max(
                r["observed_wait_ms"] for r in rows), "scope": "known domain processes and public routes only"}
