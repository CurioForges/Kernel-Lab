# Observe delivery storage while a real SDK handler is held at Started.
import json
import subprocess

from oracles.ledger import jsonl, snapshot
from scenarios.cases.delivery_policy_trajectories import POLICIES, attach, wait_for
from scenarios.recovery_fixture import state

CASE = {
    "id": "delivery_policy_inflight_storage",
    "title": "Read native ledger state while each SDK delivery policy is in flight",
    "families": ["C01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/delivery_policy_probe.py",
                "oracles/ledger.py", "scenarios/recovery_fixture.py", "scenarios/common.py",
                "scenarios/registry.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    attach(lab, "target", "work")
    attach(lab, "source", "drive")

    def rows(name):
        return jsonl(lab.root / (name + ".jsonl"))

    def phases(mid):
        return [r for r in rows("observed") if r["message_id"] == mid]

    checked = []
    for policy in POLICIES:
        label = "inflight-" + policy.lower()
        data = {"id": label, "kind": policy, "outcome": "success"}
        result_path = lab.root / (label + ".json")
        gate = lab.root / ("release-" + label)
        args = [str(lab.args.kernel), *lab.call_args("source.drive", "Drive", data)]
        with result_path.open("wb") as out, result_path.with_suffix(".stderr").open("wb") as err:
            caller = subprocess.Popen(args, cwd=lab.root, env=lab.env, stdout=out, stderr=err)
            try:
                mid = wait_for(lambda: next((r["id"] for r in rows("submitted") if r["case"] == label),
                                            None), label + " sent")
                entry = {"case": label, "id": mid, "kind": policy}
                wait_for(lambda: entry in rows("entries"), label + " handler entry")
                started = wait_for(lambda: phases(mid) if any(r["status"] == "started"
                                   for r in phases(mid)) else None, label + " Started")
                assert [r["status"] for r in started] == ["sent", "received", "started"]
                before = state(lab.db, mid)
                assert [r[0] for r in before["live"]] == (["started"] if policy == "Durable" else [])
                assert len(before["outbox"]) == (1 if policy == "Durable" else 0)
                assert not before["audit"]
                assert entry not in rows("effects") and not gate.exists() and caller.poll() is None
                lab.save(lab.root / (label + "-before.json"), {
                    "policy": policy, "message_id": mid, "entry": entry, "stages": started,
                    "live_status": [r[0] for r in before["live"]], "outbox_count": len(before["outbox"]),
                    "audit_count": len(before["audit"]), "effect_seen": False})
                gate.touch(exist_ok=False)
                rc = caller.wait(timeout=12)
            finally:
                if caller.poll() is None:
                    caller.kill()
                    caller.wait(timeout=5)
        reply = json.loads(result_path.read_text(encoding="utf-8"))
        assert rc == 0 and reply["status"] == "completed", reply
        result = reply["data"]["result"]
        assert reply["data"]["sent_id"] == result["message_id"] == mid
        assert result["status"] == "completed" and result["data"] == {"marker": label}
        assert [r["status"] for r in phases(mid)] == ["sent", "received", "started", "completed"]
        assert rows("effects").count(entry) == 1
        after = state(lab.db, mid)
        assert not after["live"] and not after["outbox"]
        assert [r[0] for r in after["audit"]] == (["completed"] if policy == "Durable" else [])
        if after["audit"]:
            assert json.loads(after["audit"][0][1]) == result["data"]
        checked.append(entry)
    assert len({r["id"] for r in checked}) == 3
    assert rows("entries") == rows("effects") == checked
    ledger = snapshot(lab.db)
    assert ledger["live"] == ledger["outbox"] == 0 and not ledger["duplicate_terminal"]
    return {"policies": [r["kind"] for r in checked], "gated_started_snapshots": 3,
            "completed_once": 3}
