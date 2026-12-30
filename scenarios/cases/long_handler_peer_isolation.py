"""Keep a real handler in flight while exercising an unrelated worker."""
import json
import subprocess
import time

from oracles.ledger import executions, jsonl, query
from scenarios.cases.rolling_generation_contracts import spec, wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "long_handler_peer_isolation", "title": "Independent worker stays responsive during a gated handler",
    "families": ["E07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_contract_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/cases/rolling_generation_contracts.py",
                "scenarios/recovery_fixture.py", "scenarios/common.py"],
}

PROBE_LIMIT = 2.0
MIN_HOLD = 1.25


def run(lab):
    assert lab.ctl("attach", "--spec", spec(lab, "old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1]
             .get("data", {}).get("count") == 1, "long handler registered")
    lab.attach("worker0", "initial")

    def timed(fn):
        start = time.monotonic()
        result = fn()
        seconds = time.monotonic() - start
        assert seconds < PROBE_LIMIT, seconds
        return result, seconds

    def catalog():
        rc, reply = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and reply["data"]["routes"] == ["worker0.echo"], reply

    def call(label, generation):
        receipt = require(lab.cli(*lab.call_args("worker0.echo", "Echo", {"id": label, "mode": "echo"}),
                                  timeout=PROBE_LIMIT), "completed")
        assert receipt["data"] == {"id": label, "role": "worker0", "generation": generation}
        audit = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (receipt["message_id"],))
        assert len(audit) == 1 and (audit[0][0], json.loads(audit[0][1])) == ("completed", receipt["data"])
        return receipt["message_id"]

    def recycle(generation):
        rc, reply = lab.ctl("detach", "worker0")
        assert rc == 0, reply
        lab.names.remove("worker0")
        assert lab.ctl("handlers", "--target", "worker0.echo", "--json")[1]["data"]["count"] == 0
        lab.attach("worker0", generation)
        catalog()

    _, b_query = timed(catalog)
    first, b_work = timed(lambda: call("baseline", "initial"))
    _, b_lifecycle = timed(lambda: recycle("baseline-active"))
    out_path = lab.root / "long-worker-receipt.json"
    with out_path.open("wb") as out:
        args = lab.call_args("worker.work", "Work", {"legacy": "held"})
        client = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root,
                                  env=lab.env, stdout=out, stderr=out)
        gate = lab.root / "release-old"
        try:
            entered = wait_for(lambda: jsonl(lab.root / "old-entered.jsonl"), "long handler entered")
            mid = entered[0]["id"]
            wait_for(lambda: [r[0] for r in state(lab.db, mid)["live"]] == ["started"], "Started")
            start = time.monotonic()

            def held():
                assert not gate.exists() and client.poll() is None
                assert [r[0] for r in state(lab.db, mid)["live"]] == ["started"]
                assert not jsonl(lab.root / "old-effect.jsonl")

            _, qtime = timed(catalog)
            held()
            second, worktime = timed(lambda: call("during", "baseline-active"))
            held()
            _, ltime = timed(lambda: recycle("isolated"))
            held()
            third, aftertime = timed(lambda: call("after-peer-recycle", "isolated"))
            held()
            remainder = MIN_HOLD - (time.monotonic() - start)
            if remainder > 0:
                time.sleep(remainder)
            held()
            hold = time.monotonic() - start
            assert hold >= MIN_HOLD
            gate.touch(exist_ok=False)
            assert client.wait(timeout=5) == 0
        finally:
            if not gate.exists():
                gate.touch()
            if client.poll() is None:
                client.kill()
                client.wait(timeout=5)
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["status"] == "completed" and result["message_id"] == mid
    assert result["data"] == {"old_result": "held"}
    assert jsonl(lab.root / "old-effect.jsonl") == entered
    assert [r["message_id"] for r in executions(lab.root)] == [first, second, third]
    return {"hold_at_least_s": MIN_HOLD, "observed_gate_duration_s": hold, "probe_envelope_s": PROBE_LIMIT,
            "baseline_probe_s": {"catalog": b_query, "business": b_work, "lifecycle": b_lifecycle},
            "overlap_probe_s": {"catalog": qtime, "business": worktime, "lifecycle": ltime,
                                "business_after_recycle": aftertime},
            "effect_count_held": 1, "effect_count_peer": 3}
