"""Independent business audit plus public Python SDK wait/result ownership."""
import json
from pathlib import Path
import subprocess
import sys
import time

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "python_result_slots", "title": "Python result slots survive local timeout and return to baseline",
    "families": ["L02", "L03", "L06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/result_slot_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
MODES = (("request", False), ("request", True), ("manual", False), ("manual", True),
         ("parallel", False), ("in_use", False), ("timeout", False), ("forget", False),
         ("request_timeout", False), ("request_cancel", True), ("manual_cancel", False), ("wait_none", False))
LOCAL_CUTS = ("request_timeout", "request_cancel", "manual_cancel")


def exercise(lab, mode, fail, label):
    data = {"case": label, "mode": mode, "fail": fail}
    if mode not in LOCAL_CUTS and mode != "wait_none":
        return require(lab.call("source.test", "Test", data), "completed")["data"]
    args = lab.call_args("source.test", "Test", data)
    caller = subprocess.Popen([str(lab.args.kernel), *args],
                              cwd=lab.root, env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        def observe_cut():
            if caller.poll() is not None:
                stdout, _ = caller.communicate(timeout=2)
                raise AssertionError(f"caller exited before local stop checkpoint: {stdout}")
            marker = "-unbounded-wait" if mode == "wait_none" else "-local-stop"
            return (lab.root / (label + marker)).exists()

        wait_for(observe_cut, label + " local wait ended")
        mid = json.loads((lab.root / (label + "-entered.json")).read_text(encoding="utf8"))["id"]
        gate_start = time.monotonic_ns()
        if mode == "wait_none":
            time.sleep(2.75)
            assert caller.poll() is None, "caller exited with timeout=None before release"
        gate_elapsed = time.monotonic_ns() - gate_start
        assert query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)) == [("started",)]
        assert query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,)) == [(1,)]
        assert not query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,))
        (lab.root / (label + "-release")).touch(exist_ok=False)
        stdout, _ = caller.communicate(timeout=10)
        raw = json.loads(stdout)
        if mode == "wait_none":
            lab.save(lab.root / "wait-none-checkpoint.json", {
                "args": args, "returncode": caller.returncode, "reply": raw,
                "inner_id": mid, "gate_elapsed_ns": gate_elapsed,
                "started_and_no_terminal_before_release": True,
            })
            assert raw["data"]["wait_elapsed_ns"] >= 2_750_000_000
        return require((caller.returncode, raw), "completed")["data"]
    finally:
        if caller.poll() is None:
            caller.kill()
            caller.communicate(timeout=5)


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/result_slot_probe.py"
    for role, route in (("target", "work"), ("source", "test")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + route, "--json")[1]
                 .get("data", {}).get("count"), role + " ready")
    ids = set()
    cases = []
    executions = []
    for mode, fail in MODES:
        label = f"{mode}-{'bad' if fail else 'ok'}"
        result = exercise(lab, mode, fail, label)
        ident = json.loads((lab.root / (label + "-entered.json")).read_text(encoding="utf8"))
        mid = ident["id"]
        status, data = ("execution_failed" if fail else "completed"), {"label": label, "accept": not fail}
        assert mid not in ids and ident["label"] == label
        ids.add(mid)
        executions.append(ident)
        assert result["expected"] == {"id": mid, "status": status, "data": data}
        assert result["slots_before"] == result["slots_after"] == 0
        assert result["local"] == {"in_use": ["result_in_use"], "timeout": ["timeout"],
                                   "forget": ["forgotten"], "request_timeout": ["timeout"],
                                   "request_cancel": ["cancel"], "manual_cancel": ["cancel"]}.get(mode, [])
        assert result["consumers"] == {"parallel": 2, "in_use": 2, "forget": 0,
                                       "request_timeout": 0, "request_cancel": 0}.get(mode, 1)
        rows = query(lab.db, "SELECT source_domain,target,status,data FROM audit WHERE message_id=?", (mid,))
        assert len(rows) == 1 and (*rows[0][:3], json.loads(rows[0][3])) == ("source", "target.work", status, data)
        assert not query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))
        assert not query(lab.db, "SELECT delivery_id FROM kernel_outbox WHERE delivery_id=?", (mid,))
        cases.append({"mode": mode, "business": status, "local": result["local"],
                      "consumers": result["consumers"], "slots_after": result["slots_after"]})
    assert jsonl(lab.root / "result-target-executions.jsonl") == executions
    return {"cases": cases, "verified_unique_terminal_rows": len(ids), "sdk": "python",
            "independently_observed_live_cut_after_local_stop": list(LOCAL_CUTS)}
