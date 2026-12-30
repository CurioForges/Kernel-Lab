"""Retain actual read-only ledger snapshots during ordinary gated transient work."""
import json
import sqlite3
import subprocess

from oracles.ledger import jsonl
from scenarios.cases.delivery_policy_trajectories import attach, wait_for

CASE = {
    "id": "transient_inflight_persistence", "title": "Non-durable in-flight messages do not enter the persistent ledger",
    "families": ["C12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/delivery_policy_probe.py", "oracles/ledger.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def snapshot(db, mid):
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        conn.execute("BEGIN")
        return {
            "live": conn.execute("SELECT status,data FROM messages WHERE message_id=?", (mid,)).fetchall(),
            "audit": conn.execute("SELECT status,data FROM audit WHERE message_id=?", (mid,)).fetchall(),
            "outbox": conn.execute("SELECT delivery_id,frame FROM kernel_outbox WHERE delivery_id=?", (mid,)).fetchall(),
        }


def run(lab):
    attach(lab, "target", "work")
    attach(lab, "source", "drive")
    seen_ids = []
    for kind in ("Durable", "Volatile", "Ephemeral"):
        label = "inflight-" + kind
        gate = lab.root / ("release-" + label)
        data = {"id": label, "kind": kind, "outcome": "success"}
        path = lab.root / (label + ".json")
        with path.open("wb") as out, path.with_suffix(".stderr").open("wb") as err:
            proc = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.drive", "Drive", data)],
                                    cwd=lab.root, env=lab.env, stdout=out, stderr=err)
            try:
                def records(name):
                    return jsonl(lab.root / (name + ".jsonl"))
                mid = wait_for(lambda: next((r["id"] for r in records("submitted") if r["case"] == label), None),
                               label + " real submission")
                entry = {"case": label, "id": mid, "kind": kind}
                wait_for(lambda: entry in records("entries"), label + " actual target entry")
                wait_for(lambda: any(r["message_id"] == mid and r["status"] == "started"
                                    for r in records("observed")), label + " source saw Started")
                stages = [r for r in records("observed") if r["message_id"] == mid]
                assert [x["status"] for x in stages] == ["sent", "received", "started"]
                assert not gate.exists() and entry not in records("effects") and proc.poll() is None
                live = snapshot(lab.db, mid)
                assert not gate.exists() and entry not in records("effects") and proc.poll() is None
                evidence = {"id": mid, "policy": kind, "entry": entry, "receipts": stages,
                            "gate_exists": gate.exists(), "caller_active": proc.poll() is None,
                            "effects_at_snapshot": records("effects"), "persistent": live}
                lab.save(lab.root / (label + "-held.json"), evidence)
                if kind == "Durable":
                    assert [r[0] for r in live["live"]] == ["started"] and len(live["outbox"]) == 1
                    assert live["outbox"][0][0] == mid
                else:
                    assert not live["live"] and not live["outbox"]
                assert not live["audit"]
                gate.touch(exist_ok=False)
                assert proc.wait(timeout=12) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
        outer = json.loads(path.read_bytes())
        assert outer["status"] == "completed" and outer["data"]["sent_id"] == mid
        terminal = outer["data"]["result"]
        assert (terminal["message_id"], terminal["status"], terminal["data"]) == (mid, "completed", {"marker":label})
        assert [r["status"] for r in records("observed") if r["message_id"] == mid] == ["sent","received","started","completed"]
        assert records("entries") == records("effects")
        seen_ids.append(mid)
    assert len(set(seen_ids)) == 3
    return {"inflight_snapshots":3,"real_business_executions":3,"temporary_transport_not_measured":True}
