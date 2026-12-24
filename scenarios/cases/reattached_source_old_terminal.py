"""Use a new same-name SDK generation before an old delivery completes."""
import json
from pathlib import Path
import subprocess
import sys

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.recovery_fixture import state
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.cases.candidate_startup_rejections import has_running_pid

CASE = {
    "id":"reattached_source_old_terminal","title":"Old delivered result is not routed to a reattached source",
    "families":["C09"],"scope":"partial family sample","platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/python/reattached_old_terminal_probe.py","oracles/ledger.py",
               "scenarios/common.py","scenarios/recovery_fixture.py","scenarios/cases/source_disconnect.py",
               "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    fixture=Path(__file__).resolve().parents[2]/"domains/python/reattached_old_terminal_probe.py"
    def attach(role,generation,handler):
        spec=lab.root/(role+"-"+generation+".json")
        lab.save(spec,{"domain_id":role,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(fixture),role,generation,str(lab.root)],"env":{"PYTHONPATH":str(lab.sdk)},
                       "auto_restart":False})
        rc,reply=lab.ctl("attach","--spec",str(spec))
        assert rc==0,reply
        lab.names.add(role)
        eventually(lambda:route_count(lab,role+"."+handler)==1,role+" ready")
        data=lab.ctl("handlers","--target",role+"."+handler,"--json")[1]["data"]
        route,=data["handlers"]
        return {"pid":reply["data"]["pid"],"instance_id":route["instance_id"]}
    target=attach("target","stable","work")
    old=attach("source","old","drive")
    with (lab.root/"old-caller.json").open("wb") as out:
        caller=subprocess.Popen([str(lab.args.kernel),*lab.call_args("source.drive","Drive",{})],
                                 cwd=lab.root,env=lab.env,stdout=out,stderr=out)
        try:
            entry=eventually(lambda:next(iter(jsonl(lab.root/"entries.jsonl")),None),"old target entry")
            mid=entry["id"]
            assert entry=={"id":mid,"marker":"old","pid":target["pid"]}
            before=eventually(lambda:state(lab.db,mid) if state(lab.db,mid)["live"] and
                              state(lab.db,mid)["live"][0][0]=="started" else None,"old Started")
            assert len(before["outbox"])==1 and not before["audit"] and not (lab.root/"effects.jsonl").exists()
            assert caller.poll() is None
            rc,reply=lab.ctl("detach","source")
            assert rc==0,reply
            lab.names.remove("source")
            eventually(lambda:not has_running_pid(old["pid"]),"old source exited")
            assert state(lab.db,mid)==before and has_running_pid(target["pid"])
            new=attach("source","new","inspect")
            assert new["pid"]!=old["pid"] and new["instance_id"]!=old["instance_id"]
            def inspect():
                return require(lab.call("source.inspect","Inspect",{"old":mid}),"completed")["data"]
            baseline=inspect()
            assert baseline["old_lookup"]=="unknown_message" and baseline["pid"]==new["pid"]
            assert state(lab.db,mid)==before and not (lab.root/"release-old").exists()
            lab.save(lab.root/"before-release.json",{"old":old,"new":new,"target":target,"message_id":mid,
                     "state":before,"new_source":baseline})
            (lab.root/"release-old").touch(exist_ok=False)
            final=eventually(lambda:state(lab.db,mid) if state(lab.db,mid)["audit"] else None,"old completed")
            assert not final["live"] and not final["outbox"] and len(final["audit"])==1
            assert final["audit"][0][0]=="completed" and json.loads(final["audit"][0][1])=={"marker":"old","pid":target["pid"]}
            after=inspect()
            assert after==baseline
            result=require(lab.call("source.drive","Drive",{}),"completed")["data"]
            fresh=result["id"]
            assert fresh!=mid and result["result"]["message_id"]==fresh and result["result"]["status"]=="completed"
            assert result["result"]["data"]=={"marker":"new","pid":target["pid"]}
            last=inspect()
            assert last==baseline
            assert baseline["stats"]["unmatched_receipts"]==baseline["stats"]["orphans"]==baseline["stats"]["results"]==0
            assert baseline["stats"]["transport_closed"] is False
            assert state(lab.db,mid)==final
            new_state=state(lab.db,fresh)
            assert not new_state["live"] and not new_state["outbox"] and len(new_state["audit"])==1
            assert new_state["audit"][0][0]=="completed" and json.loads(new_state["audit"][0][1])==result["result"]["data"]
            expected=[entry,{"id":fresh,"marker":"new","pid":target["pid"]}]
            assert jsonl(lab.root/"entries.jsonl")==jsonl(lab.root/"effects.jsonl")==expected
            assert jsonl(lab.root/"source-inspections.jsonl")==[baseline,after,last]
            caller.wait(timeout=10)
            assert caller.returncode!=0
            value={"old_message_id":mid,"new_message_id":fresh,"old":old,"new":new,"target":target,
                   "old_final":final,"new_final":new_state,"inspections":[baseline,after,last],
                   "positive_control":result,"old_caller_exit":caller.returncode}
            lab.save(lab.root/"reconnect-witness.json",value)
            return value
        finally:
            (lab.root/"release-old").touch()
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)
