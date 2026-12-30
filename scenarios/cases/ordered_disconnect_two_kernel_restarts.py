"""Verify two rounds of recovery with real in-flight work on the same ledger."""
import json
import time

from oracles.ledger import jsonl, snapshot
from scenarios.cases.kernel_exit_effects import CASE as EFFECT_CASE, run_variant
from scenarios.cases.ordered_source_target_kernel_restart import CASE as ORDER_CASE, run_order
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "ordered_disconnect_two_kernel_restarts",
    "title": "Ordered domain exits then two dirty kernel restarts retain the same delivery history",
    "families": ["M05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": list(dict.fromkeys([*ORDER_CASE["sources"], *EFFECT_CASE["sources"],
               "scenarios/cases/ordered_source_target_kernel_restart.py", "scenarios/cases/kernel_exit_effects.py",
               "scenarios/cases/target_exit_effects.py"])),
}


def run(lab):
    first_kernel = lab.p
    first = run_order(lab, ("source", "target"))
    first_ready = time.monotonic_ns()
    second_kernel = lab.p
    saved = json.loads((lab.root / "ordered-restart-checkpoint.json").read_text(encoding="utf8"))
    old_ids = saved["original_message_ids"]
    controls = saved["fresh_message_ids"]
    initial = {mid: state(lab.db, mid) for mid in [*old_ids, *controls]}
    files = {}
    for role in ("target", "peer"):
        for generation in ("original", "fresh"):
            for kind in ("entered", "effect"):
                path = lab.root / f"{role}-{generation}-{kind}.jsonl"
                files[path] = path.read_bytes() if path.exists() else None

    # A separate handler writes one real partial effect and holds its response
    # with a new Started/outbox delivery before killing the second kernel.
    second = run_variant(lab, "secondwork", "during_effect", b"part-one\n")
    second_ready = time.monotonic_ns()
    third_kernel = lab.p
    assert len({p.pid for p in (first_kernel, second_kernel, third_kernel)}) == 3
    assert all(p.poll() is not None for p in (first_kernel, second_kernel)) and third_kernel.poll() is None
    assert first_ready < second_ready
    assert all(state(lab.db, mid) == row for mid, row in initial.items())
    assert all((p.read_bytes() if p.exists() else None) == value for p, value in files.items())
    last_mid = second["message_id"]
    assert last_mid not in initial
    last = state(lab.db, last_mid)
    assert last["live"] == last["outbox"] == [] and len(last["audit"]) == 1
    status, body = last["audit"][0]
    assert status == "execution_failed" and json.loads(body)["execution_outcome"] == "unknown"
    # Reuse the original target name for a fresh effect after the second recovery.
    from scenarios.cases.source_disconnect import attach
    attach(lab, "target", "finish", "aftersecond")
    response = require(lab.call("target.finish", "Finish", {}), "completed")
    control = response["message_id"]
    assert control not in {*initial, last_mid}
    assert jsonl(lab.root / "target-aftersecond-effect.jsonl") == [{"message_id": control}]
    assert [r[0] for r in state(lab.db, control)["audit"]] == ["completed"]
    assert all(state(lab.db, mid) == row for mid, row in initial.items()) and state(lab.db, last_mid) == last
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0 and not ledger["duplicate_terminal"]
    lab.save(lab.root / "two-restarts-checkpoint.json", {"old_kernel_pids": [first_kernel.pid, second_kernel.pid],
             "third_kernel_pid": third_kernel.pid, "ready_ns": [first_ready, second_ready],
             "second_interrupted_id": last_mid, "final_control_id": control})
    return {"first_order": first["observed_order"], "native_terminations": [first["kernel_termination"], second["termination"]],
            "distinct_kernel_processes": 3, "terminal_history_rows_rechecked": len(initial),
            "unknown_interrupted_deliveries": 3, "second_partial_effect_hex": second["old_effect_hex"],
            "previous_effect_files_unchanged": True, "post_second_restart_new_effects": 1,
            "final_outbox_rows": 0}
