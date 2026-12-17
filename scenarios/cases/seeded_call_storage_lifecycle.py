"""Fixed-seed supported operations checked against an independent small reference model."""
import json
import random

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "seeded_call_storage_lifecycle",
    "title": "Seeded call, storage and lifecycle schedule agrees with an independent model",
    "families": ["M06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}
SEEDS = (317, 104729)
ACTIONS = ("call", "call", "call", "write", "write", "write", "read", "read", "roll", "roll")


def run(lab):
    def domains():
        rc, row = lab.ctl("list")
        assert rc == 0, row
        return {d["domain_id"]: d for d in row["data"]["domains"]}

    schedules = []
    for index, seed in enumerate(SEEDS):
        role = f"worker{index}"
        order = list(ACTIONS)
        random.Random(seed).shuffle(order)
        schedules.append({"seed": seed, "worker": role, "schedule": order})
    lab.save(lab.root / "model-schedules.json", {"source": "CLI", "fixture": "domains/python/probe.py",
                                                 "sequences": schedules})

    totals = []
    for seq in schedules:
        role = seq["worker"]
        generation = "old"
        lab.attach(role, generation)
        pid = domains()[role]["pid"]
        assert has_running_pid(pid)
        retired, written, expected_trace, message_ids = [], set(), [], set()

        def read_storage():
            payload = require(lab.call(role + ".read", "Read", {}), "completed")["data"]
            rows = [(x["record_id"], x["data"]) for x in payload["items"]]
            assert sorted(rows) == [(key, {"id": key}) for key in sorted(written)], rows

        for step, op in enumerate(seq["schedule"]):
            label = f"{role}-{step}"
            if op == "roll":
                generation = f"generation-{step}"
                rc, result = lab.attach(role, generation, update=True)
                assert rc == 0, result
                retired.append(pid)
                pid = domains()[role]["pid"]
                assert pid != retired[-1] and has_running_pid(pid)
                wait_for(lambda: not has_running_pid(retired[-1]), "retired worker gone")
            elif op == "read":
                read_storage()
            else:
                mode = "store" if op == "write" else "echo"
                r = require(lab.echo(label, mode, target=role + ".echo"), "completed")
                expected = {"id": label, "role": role, "generation": generation}
                assert r["data"] == expected, r
                mid = r["message_id"]
                assert mid not in message_ids
                message_ids.add(mid)
                audit = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
                assert [(status, json.loads(data)) for status, data in audit] == [("completed", expected)], audit
                expected_trace.append({"id": label, "role": role, "generation": generation,
                                       "message_id": mid, "mode": mode})
                if op == "write":
                    written.add(label)
            assert domains()[role]["pid"] == pid
        read_storage()
        assert jsonl(lab.root / (role + "-executions.jsonl")) == expected_trace
        assert lab.ctl("detach", role)[0] == 0
        lab.names.remove(role)
        retired.append(pid)
        wait_for(lambda: not has_running_pid(pid), "detached worker gone")
        assert not domains(), "lab worker remained registered"
        rc, routes = lab.ctl("handlers", "--target", role + ".echo", "--json")
        assert rc == 0 and routes["data"]["count"] == 0, routes
        assert not any(map(has_running_pid, retired)), retired
        persisted = query(lab.db, f"SELECT record_id,data FROM store_{role} WHERE category='proof'")
        assert sorted((key, json.loads(value)) for key, value in persisted) == [
            (key, {"id": key}) for key in sorted(written)], persisted
        totals.append({"seed": seq["seed"], "schedule": seq["schedule"], "direct_echo_entries": len(expected_trace),
                       "persisted_records": len(written), "retired_processes": len(retired)})
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0, final
    assert not final["duplicate_terminal"], final
    return {"sequences": totals, "operation_kinds": ["call", "storage", "lifecycle"],
            "bounded_ownership_snapshot": True, "injected_faults": 0}
