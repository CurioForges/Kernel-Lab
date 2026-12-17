"""Verify real, ordered SDK domain disconnects and a fresh kernel on an isolated ledger."""
import json
import subprocess
import sys
import time
from contextlib import ExitStack

from oracles.ledger import jsonl, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.recovery_fixture import state
from scenarios.terminal_delete_fixture import abort_owned_kernel
from scenarios.common import require

CASE = {
    "id": "ordered_source_target_kernel_restart",
    "title": "Source disconnect precedes target disconnect and kernel restart without replay",
    "families": ["M05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py", "scenarios/cases/source_disconnect.py",
                "scenarios/recovery_fixture.py", "scenarios/terminal_delete_fixture.py", "scenarios/common.py"],
}


def run(lab):
    return run_order(lab, ("source", "target"))


def run_order(lab, order):
    routes = {"source": "begin", "target": "finish", "peer": "finish"}
    clocks = {}
    old_kernel = lab.p

    def pid_for(role):
        rc, response = lab.ctl("list")
        assert rc == 0, response
        rows = [d for d in response["data"]["domains"] if d["domain_id"] == role]
        assert len(rows) == 1 and rows[0]["pid"], rows
        return rows[0]["pid"]

    def caller(stack, role, message):
        stdout = stack.enter_context((lab.root / (role + "-caller.log")).open("wb"))
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args(role + "." + routes[role], message, {})],
                             cwd=lab.root, env=lab.env, stdout=stdout, stderr=stdout, **options)

        def cleanup():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
        stack.callback(cleanup)
        return p

    def started(role):
        p = lab.root / (role + "-original-entered.jsonl")
        mid = eventually(lambda: next((r["message_id"] for r in jsonl(p)), None), role + " handler entered")
        eventually(lambda: [r[0] for r in state(lab.db, mid)["live"]] == ["started"],
                   role + " delivery Started")
        row = state(lab.db, mid)
        assert len(row["outbox"]) == 1 and not row["audit"], row
        return mid, row

    def finished(mid):
        def terminal():
            row = state(lab.db, mid)
            return row if row["audit"] else None
        row = eventually(terminal, "one terminal audit")
        assert row["live"] == row["outbox"] == [] and len(row["audit"]) == 1, row
        status, body = row["audit"][0]
        assert status == "execution_failed" and json.loads(body)["execution_outcome"] == "unknown", row
        return row

    def detach(role):
        assert has_running_pid(pids[role]) and old_kernel.poll() is None
        rc, response = lab.ctl("detach", role)
        assert rc == 0, response
        lab.names.remove(role)
        eventually(lambda: not has_running_pid(pids[role]), role + " owned process gone")
        assert route_count(lab, role + "." + routes[role]) == 0
        clocks[role + "_gone_ns"] = time.monotonic_ns()

    for role, route in routes.items():
        attach(lab, role, route, "original")
    pids = {role: pid_for(role) for role in routes}
    assert len(set(pids.values())) == 3

    with ExitStack() as stack:
        source = caller(stack, "source", "Begin")
        target_mid, target_held = started("target")
        peer = caller(stack, "peer", "Finish")
        peer_mid, peer_held = started("peer")
        assert target_mid != peer_mid and source.poll() is None and peer.poll() is None
        clocks["both_started_ns"] = time.monotonic_ns()
        detach(order[0])
        if order[0] == "source":
            assert state(lab.db, target_mid) == target_held and has_running_pid(pids["target"])
        else:
            assert has_running_pid(pids["source"])
            assert finished(target_mid)
        detach(order[1])
        target_failed = finished(target_mid)
        assert source.wait(timeout=10) != 0
        assert state(lab.db, peer_mid) == peer_held and peer.poll() is None and has_running_pid(pids["peer"])
        assert not (lab.root / "release-worker").exists()
        termination = abort_owned_kernel(lab, "ordered shutdown of isolated recovery fixture after two domain exits")
        assert old_kernel.poll() is not None
        clocks["kernel_gone_ns"] = time.monotonic_ns()
        assert peer.wait(timeout=12) != 0
        eventually(lambda: not has_running_pid(pids["peer"]), "peer from original kernel gone")

    assert clocks["both_started_ns"] < clocks[order[0] + "_gone_ns"] < clocks[order[1] + "_gone_ns"] < clocks["kernel_gone_ns"]
    lab.start()
    clocks["new_kernel_ready_ns"] = time.monotonic_ns()
    assert lab.p.pid != old_kernel.pid and clocks["kernel_gone_ns"] < clocks["new_kernel_ready_ns"]
    peer_failed = finished(peer_mid)
    assert json.loads(peer_failed["audit"][0][1])["error"] == "kernel_restarted_with_inflight_delivery"
    assert state(lab.db, target_mid) == target_failed
    for role in ("target", "peer"):
        attach(lab, role, "finish", "fresh")
    (lab.root / "release-worker").touch(exist_ok=False)
    controls = []
    for role, mid in (("target", target_mid), ("peer", peer_mid)):
        response = require(lab.call(role + ".finish", "Finish", {}), "completed")
        fresh = response["message_id"]
        assert response["data"] == {"effect": "done"} and fresh not in {target_mid, peer_mid, *controls}
        controls.append(fresh)
        assert jsonl(lab.root / (role + "-original-entered.jsonl")) == [{"message_id": mid}]
        assert not (lab.root / (role + "-original-effect.jsonl")).exists()
        assert jsonl(lab.root / (role + "-fresh-entered.jsonl")) == [{"message_id": fresh}]
        assert jsonl(lab.root / (role + "-fresh-effect.jsonl")) == [{"message_id": fresh}]
        assert [r[0] for r in state(lab.db, fresh)["audit"]] == ["completed"]
    assert state(lab.db, target_mid) == target_failed and state(lab.db, peer_mid) == peer_failed
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0 and not db["duplicate_terminal"]
    evidence = {"observed_order": [*order, "kernel_exit", "kernel_ready"], "monotonic_ns": clocks,
                "kernel_termination": termination, "old_unique_entries": 2, "old_effects": 0,
                "unknown_terminals": 2, "fresh_unique_effects": 2, "final_outbox_rows": 0}
    lab.save(lab.root / "ordered-restart-checkpoint.json", {**evidence, "pids": pids,
             "old_kernel_pid": old_kernel.pid, "new_kernel_pid": lab.p.pid,
             "original_message_ids": [target_mid, peer_mid], "fresh_message_ids": controls})
    return evidence
