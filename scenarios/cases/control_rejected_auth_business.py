"""One documented failed control authentication must not interrupt independent legitimate SDK work."""
import json
import subprocess
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.cases.rolling_generation_contracts import wait_for

CASE = {
    "id": "control_rejected_auth_business",
    "title": "Rejected local control authentication and independent SDK business",
    "families": ["K07"], "scope": "partial family sample",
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
    args = {"id":"repeat","kind":"Durable","outcome":"success","repeat_started":False}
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
            # The SDK job is already truthfully Started; the only negative control
            # request is one read-only ping on the owned isolated control endpoint.
            # Use an intentionally different synthetic token, never a real credential.
            env = dict(lab.env)
            env["ATELIER_CONTROL_TOKEN"] = "unrelated-synthetic-fixture-token"
            t0=time.monotonic_ns()
            refused=subprocess.run([str(lab.args.kernel), "control", "ping", "--pipe", lab.pipe],
                                   cwd=root, env=env, capture_output=True, encoding="utf-8", timeout=5,
                                   **({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
            t1=time.monotonic_ns()
            reply=json.loads(refused.stdout)
            assert refused.returncode!=0 and reply.get("error")=="unauthorized" and reply.get("ok") is False,reply
            assert not any(k in reply for k in ("message_id","logical_id","status"))
            after=state(lab.db,mid)
            assert before==after and not records("effects") and p.poll() is None
            assert [x["status"] for x in records("observed") if x["message_id"]==mid]==["sent","received","started"]
            rc_valid, valid=lab.ctl("ping")
            assert rc_valid==0 and valid["data"]["pong"] is True
            lab.save(root / "rejected-auth-checkpoints.json", {"id":mid,"before":before,"after":after,
                    "observed_before_release":records("observed"),"refused_reply":reply,
                    "refused_returncode":refused.returncode,"valid_reply":valid,"t0":t0,"t1":t1,
                    "target_pending":p.poll() is None,"release_exists":(root/"release-repeat").exists()})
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
    return {"id":mid,"rejected_read_only_control":1,"actual_effects":1,"original_four_stage_receipts":4}
