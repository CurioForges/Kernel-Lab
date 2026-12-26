"""Check non-durable delivery identity across a forced restart of only the isolated kernel."""
import json
import subprocess
import sys
from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import attach, wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel
from scenarios.common import require

CASE = {"id": "transient_kernel_restart", "title": "Transient Started deliveries do not replay after isolated Kernel restart",
        "families": ["C12"], "scope": "partial family sample", "platforms": ["windows", "linux"],
        "sources": ["controller/lab.py", "domains/python/delivery_policy_probe.py", "oracles/ledger.py",
                    "scenarios/cases/delivery_policy_trajectories.py", "scenarios/cases/candidate_startup_rejections.py",
                    "scenarios/recovery_fixture.py", "scenarios/terminal_delete_fixture.py", "scenarios/common.py",
                    "oracles/recovery.py", "oracles/transaction_fault.py"]}


def run(lab):
    expected_entries, expected_effects, witnesses = [], [], []
    ids, logical_ids = set(), set()
    def records(name):
        return jsonl(lab.root / (name + ".jsonl"))
    def pids():
        rc, reply = lab.ctl("list")
        assert rc == 0, reply
        rows = {r["domain_id"]: r["pid"] for r in reply["data"]["domains"]}
        return [lab.p.pid, rows["source"], rows["target"]]

    for kind in ("Volatile", "Ephemeral"):
        attach(lab, "target", "work")
        attach(lab, "source", "drive")
        original_pids = pids()
        label = kind + "-old"
        payload = {"id": label, "kind": kind, "outcome": "success"}
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.drive", "Drive", payload)],
                             cwd=lab.root, env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}))
        try:
            old = wait_for(lambda: next((r["id"] for r in records("submitted") if r["case"] == label), None),
                           label + " sent")
            entry = {"case": label, "id": old, "kind": kind}
            wait_for(lambda: entry in records("entries"), label + " entered")
            started = wait_for(lambda: next((r for r in records("observed") if r["message_id"] == old and r["status"] == "started"), None), label + " Started")
            pending, = query(lab.db, "SELECT message_id FROM messages WHERE target='source.drive' AND status='started'")
            outer = pending[0]
            inner_before, outer_before = state(lab.db, old), state(lab.db, outer)
            assert not any(inner_before.values()) and [r[0] for r in outer_before["live"]] == ["started"]
            assert len(outer_before["outbox"]) == 1 and not outer_before["audit"] and p.poll() is None
            expected_entries.append(entry)
            assert records("entries") == expected_entries and records("effects") == expected_effects
            lab.save(lab.root / (kind + "-before.json"), {"inner": old, "outer": outer, "pids": original_pids,
                    "inner_state": inner_before, "outer_state": outer_before, "started": started})
            termination = abort_owned_kernel(lab, kind + " actual Started, no durable inner state")
            wait_for(lambda: all(not has_running_pid(pid) for pid in original_pids), "all owned old processes exited")
            try:
                raw, err = p.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                raw, err = p.communicate(timeout=5)
            lab.save(lab.root / (kind + "-interrupted-cli.json"), {"exit": p.returncode, "stdout": raw, "stderr": err})
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate(timeout=5)
        lab.start()
        assert lab.p.pid != original_pids[0]
        recovery = state(lab.db, outer)
        assert not recovery["live"] and not recovery["outbox"] and len(recovery["audit"]) == 1
        status, data = recovery["audit"][0]
        d = json.loads(data)
        assert status == "execution_failed" and d["error"] == "kernel_restarted_with_inflight_delivery" and d["execution_outcome"] == "unknown"
        assert not any(state(lab.db, old).values())
        attach(lab, "target", "work")
        attach(lab, "source", "drive")
        new_pids = pids()
        assert not set(new_pids) & set(original_pids)
        fresh_label = kind + "-new"
        (lab.root / ("release-" + fresh_label)).touch(exist_ok=False)
        reply = require(lab.call("source.drive", "Drive", {"id": fresh_label, "kind": kind, "outcome": "success"}), "completed")
        fresh = reply["data"]["sent_id"]
        result = reply["data"]["result"]
        assert result["message_id"] == fresh and result["status"] == "completed" and result["data"] == {"marker": fresh_label}
        trace = [r for r in records("observed") if r["message_id"] == fresh]
        assert [r["status"] for r in trace] == ["sent", "received", "started", "completed"]
        assert started["seq"] == trace[-1]["seq"] and started["logical_id"] != trace[-1]["logical_id"]
        assert len({old, fresh} | ids) == len(ids) + 2
        assert len({started["logical_id"], trace[-1]["logical_id"]} | logical_ids) == len(logical_ids) + 2
        ids.update((old, fresh)); logical_ids.update((started["logical_id"], trace[-1]["logical_id"]))
        entry = {"case": fresh_label, "id": fresh, "kind": kind}
        expected_entries.append(entry); expected_effects.append(entry)
        assert records("entries") == expected_entries and records("effects") == expected_effects
        assert [r["status"] for r in records("observed") if r["message_id"] == old] == ["sent", "received", "started"]
        assert not any(state(lab.db, fresh).values()) and not any(state(lab.db, old).values())
        witnesses.append({"policy": kind, "old": old, "outer": outer, "fresh": fresh, "fresh_outer": reply,
                          "old_pids": original_pids, "new_pids": new_pids, "termination": termination, "recovery": recovery})
        for role in ("source", "target"):
            rc, out = lab.ctl("detach", role)
            assert rc == 0, out
            lab.names.remove(role)
    assert all(not any(state(lab.db, mid).values()) for mid in ids)
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0 and not snap["duplicate_terminal"]
    lab.save(lab.root / "restart-witness.json", witnesses)
    return {"policies": 2, "old_not_replayed": 2, "new_effects": 2, "outer_recovered": 2}

