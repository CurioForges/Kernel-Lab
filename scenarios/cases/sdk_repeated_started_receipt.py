"""Actual repeated truthful Started through the public SDK, on a single live delivery."""
import json
import subprocess
import sys
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "sdk_repeated_started_receipt",
    "title": "A duplicate Started receipt for a real owned delivery is absorbed",
    "families": ["C07"], "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/repeated_started_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/recovery_fixture.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    root = lab.root
    script = Path(__file__).resolve().parents[2] / "domains/python/repeated_started_probe.py"
    for role, handler in [("target", "work"), ("source", "drive")]:
        spec = root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(root),
                       "args": [str(script), role, str(root)], "auto_restart": False,
                       "env": {"PYTHONPATH": str(lab.sdk)}})
        assert lab.ctl("attach", "--spec", str(spec))[0] == 0
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role+"."+handler, "--json")[1]
                 .get("data", {}).get("count")==1, role+" ready")
    def records(name):
        return jsonl(root / (name+".jsonl"))
    args = {"id":"repeat","kind":"Durable","outcome":"success","repeat_started":True}
    path = root / "repeat.json"
    with path.open("wb") as out, (root / "repeat.stderr").open("wb") as err:
        p = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.drive", "Drive", args)],
                             cwd=root, env=lab.env, stdout=out, stderr=err,
                             **({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
        try:
            mid = wait_for(lambda: next((r["id"] for r in records("submitted")),None), "real submission")
            wait_for(lambda: any(x["message_id"]==mid and x["status"]=="started"
                                 for x in records("observed")), "authoritative Started")
            wait_for(lambda: records("entries"), "actual target entry")
            before=state(lab.db,mid)
            assert [x[0] for x in before["live"]]==["started"] and len(before["outbox"])==1
            assert not before["audit"] and not records("effects")
            (root / "repeat-started").touch(exist_ok=False)
            wait_for(lambda: records("repeated"),"actual SDK duplicate and readback barrier")
            after=state(lab.db,mid)
            lab.save(root / "repeated-checkpoints.json", {"id":mid,"before":before,"after":after,
                    "observed_before_release":records("observed")})
            assert before==after and not records("effects") and p.poll() is None
            assert records("repeated")[0]["id"]==mid
            assert [x["status"] for x in records("observed") if x["message_id"]==mid]==["sent","received","started"]
            (root / "release-repeat").touch(exist_ok=False)
            rc=p.wait(timeout=12)
        finally:
            if p.poll() is None:
                p.kill(); p.wait(timeout=5)
    outer=require((rc,json.loads(path.read_text(encoding="utf8"))),"completed")
    assert outer["data"]["sent_id"]==mid and outer["data"]["result"]["message_id"]==mid
    assert outer["data"]["result"]["status"]=="completed" and outer["data"]["result"]["data"]=={"marker":"repeat"}
    assert [x["status"] for x in records("observed") if x["message_id"]==mid]==["sent","received","started","completed"]
    assert records("entries")==records("effects")==[{"case":"repeat","id":mid,"kind":"Durable"}]
    assert query(lab.db,"SELECT status,data FROM audit WHERE message_id=?",(mid,))==[("completed",'{"marker":"repeat"}')]
    assert not state(lab.db,mid)["live"] and not state(lab.db,mid)["outbox"]
    return {"id":mid,"repeated_truthful_started":1,"actual_effects":1,"original_four_stage_receipts":4}
