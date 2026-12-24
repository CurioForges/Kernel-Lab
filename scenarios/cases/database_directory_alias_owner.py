"""Ordinary path alias points at the existing isolated database owner."""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from oracles.ledger import jsonl, query
from oracles.recovery import unchanged
from scenarios.cases.database_canonical_owner import OWNER_ERROR, process_options
from scenarios.cases.source_disconnect import attach, eventually
from scenarios.recovery_fixture import state

CASE = {
    "id": "database_directory_alias_owner",
    "title": "An ordinary directory alias preserves database owner identity",
    "families": ["A09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/disconnect_probe.py", "oracles/ledger.py",
                "oracles/recovery.py", "scenarios/cases/database_canonical_owner.py",
                "scenarios/cases/source_disconnect.py", "scenarios/recovery_fixture.py"],
}


def run(lab):
    db = lab.db.resolve(strict=True)
    alias = lab.root.parent / "ordinary-directory-alias"
    assert not alias.exists() and not alias.is_symlink()
    if sys.platform == "win32":
        # A normal directory junction does not require enabling developer mode.
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(lab.root.resolve())],
                       check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        kind = "junction"
        assert alias.is_junction()
    else:
        alias.symlink_to(lab.root.resolve(), target_is_directory=True)
        kind = "symlink"
        assert alias.is_symlink()
    other = alias / db.name
    assert other.samefile(db) and str(other) != str(db)
    a,b=db.stat(),other.stat()
    assert (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
    owner = lab.p
    try:
        attach(lab, "source", "begin", "original")
        attach(lab, "target", "finish", "original")
        entered = lab.root / "target-original-entered.jsonl"
        effect = lab.root / "target-original-effect.jsonl"
        gate = lab.root / "release-worker"
        with (lab.root / "alias-source-call.log").open("wb") as out:
            caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("source.begin", "Begin", {})],
                                      cwd=lab.root, env=lab.env, stdout=out, stderr=out, **process_options())
            try:
                mid = eventually(lambda: next((r["message_id"] for r in jsonl(entered)), None), "target entered")
                eventually(lambda: [r[0] for r in state(db,mid)["live"]]==["started"], "persisted Started")
                before=state(db,mid)
                assert len(before["outbox"])==1 and not before["audit"] and not effect.exists()
                pipe="atl-lab-alias-"+uuid.uuid4().hex[:18]
                args=["--db",str(other),"--root",str(lab.root/"candidate-alias"),
                      "--control-pipe",pipe,"--control-token",lab.token,"--headless"]
                with subprocess.Popen([str(lab.args.kernel),*args], cwd=lab.root,env=lab.env,
                                      stdout=subprocess.PIPE,stderr=subprocess.STDOUT,**process_options()) as candidate:
                    try:
                        output,_=candidate.communicate(timeout=8)
                    except subprocess.TimeoutExpired:
                        candidate.kill()
                        output,_=candidate.communicate(timeout=5)
                        raise AssertionError("alias contender did not refuse") from None
                diagnostic=output.decode(errors="replace").replace(lab.token,"[redacted]")
                witness={"kind":kind,"distinct_spellings":True,"db_identity":[a.st_dev,a.st_ino],
                         "alias_identity":[b.st_dev,b.st_ino],"candidate_exit":candidate.returncode,
                         "diagnostic":diagnostic,"message_id":mid,"owner_pid":owner.pid}
                lab.save(lab.root/"alias-owner.json",witness)
                assert candidate.returncode>0 and OWNER_ERROR in diagnostic
                assert lab.p is owner and owner.poll() is None and lab.ctl("ping")[0]==0
                assert caller.poll() is None and not effect.exists() and not gate.exists()
                after=state(db,mid)
                unchanged(before,after)
                lab.save(lab.root/"alias-pending-before-after.json",{"before":before,"after":after})
                gate.touch(exist_ok=False)
                caller.wait(timeout=10)
                assert caller.returncode==0
                final=state(db,mid)
                assert not final["live"] and not final["outbox"]
                assert [(s,json.loads(d)) for s,d in final["audit"]]==[("completed",{"effect":"done"})]
                assert jsonl(entered)==jsonl(effect)==[{"message_id":mid}]
                assert lab.p is owner and owner.poll() is None and lab.ctl("ping")[0]==0
                witness["unchanged_pending"]=True
                witness["original_completed_once"]=True
                lab.save(lab.root/"alias-owner.json",witness)
                return {"kind":kind,"same_file":True,"rejected":True,"original_completed_once":True}
            finally:
                if caller.poll() is None:
                    caller.kill()
                    caller.wait(timeout=5)
    finally:
        # Remove only the alias itself, never recursively remove the target directory.
        if sys.platform=="win32":
            assert alias.is_junction()
            alias.rmdir()
        else:
            assert alias.is_symlink()
            alias.unlink()
        assert not alias.exists() and db.exists()
