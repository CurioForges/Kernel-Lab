"""Verify Received and Started receipt callbacks each see the matching committed phase."""
import json
import subprocess
import sys
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {"id": "durable_stage_positive_witness", "title": "Actual Received and Started receipts after matching durable stage",
        "families": ["D04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/durable_stage_positive_probe.py", "oracles/ledger.py",
                    "scenarios/cases/delivery_policy_trajectories.py", "scenarios/common.py"]}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/durable_stage_positive_probe.py"
    for role, handler in (("target", "work"), ("source", "drive")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1].get("data", {}).get("count") == 1,
                 role + " ready")

    def read(name):
        return jsonl(lab.root / (name + ".jsonl"))

    with (lab.root / "outer.json").open("wb") as out, (lab.root / "outer.err").open("wb") as err:
        proc = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.drive", "Drive", {})],
                                cwd=lab.root, env=lab.env, stdout=out, stderr=err)
        try:
            wait_for(lambda: read("submitted") and read("started-held") and
                     len(read("source-receipt")) >= 2, "Received callback with actual Started write held")
            submitted, = read("submitted")
            mid = submitted["id"]
            held, = read("started-held")
            stages = read("source-receipt")
            assert held == {"id": mid, "status": "started"}
            assert [r["status"] for r in stages] == ["sent", "received"]
            assert not read("started-written") and not read("target-entry") and not read("effect")
            assert proc.poll() is None and query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)) == [("received",)]
            lab.save(lab.root / "received-cut.json", {"id": mid, "stages": stages, "held": held})
            (lab.root / "release-started").touch(exist_ok=False)
            wait_for(lambda: read("started-written") and read("target-entry") and
                     len(read("source-receipt")) >= 3, "Started callback and target entry")
            entry, = read("target-entry")
            stages = read("source-receipt")
            assert [r["status"] for r in stages] == ["sent", "received", "started"] and entry["id"] == mid
            written, = read("started-written")
            assert written["id"] == mid and written["bytes"] > 0
            assert all(r["message_id"] == mid and r["logical_id"] == stages[0]["logical_id"] for r in stages)
            for phase, snap in (("received", stages[1]["snapshot"]), ("started", stages[2]["snapshot"])):
                live, = snap["live"]
                assert live == [stages[0]["logical_id"], mid, stages[0]["seq"], "source", "target.work", "durable", phase]
                delivery, = snap["outbox"]
                assert delivery[0] == mid and not snap["audit"]
                assert mid in delivery[1] and stages[0]["logical_id"] in delivery[1]
            # Actual SDK handler entry need not await Kernel durable acceptance
            # of Started. The sender callback, not entry, is the phase oracle.
            target_live, = entry["snapshot"]["live"]
            assert target_live[:6] == [stages[0]["logical_id"], mid, stages[0]["seq"], "source", "target.work", "durable"]
            assert target_live[6] in ("received", "started")
            assert not entry["snapshot"]["audit"] and len(entry["snapshot"]["outbox"]) == 1
            assert not read("effect") and proc.poll() is None
            assert query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)) == [("started",)]
            lab.save(lab.root / "started-cut.json", {"id": mid, "stages": stages, "entry": entry, "written": written, "effect_count": 0})
            (lab.root / "release-admission").touch(exist_ok=False)
            assert proc.wait(timeout=12) == 0
        finally:
            for gate in ("release-started", "release-admission"):
                (lab.root / gate).touch(exist_ok=True)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
    outer = json.loads((lab.root / "outer.json").read_bytes())
    result = require((proc.returncode, outer), "completed")["data"]
    assert result["id"] == mid and result["result"]["message_id"] == mid
    assert result["result"]["status"] == "completed" and result["result"]["data"] == {"marker": "admission-control"}
    assert [r["status"] for r in read("source-receipt")] == ["sent", "received", "started", "completed"]
    assert read("effect") == [{"id": mid}]
    row, = query(lab.db, "SELECT logical_id,status,data FROM audit WHERE message_id=?", (mid,))
    assert row[:2] == (stages[0]["logical_id"], "completed") and json.loads(row[2]) == result["result"]["data"]
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0
    return {"actual_received_and_started_read_matching_committed": True, "same_delivery": True, "effects": 1,
            "terminal": "completed", "internal_precommit_injected": False}