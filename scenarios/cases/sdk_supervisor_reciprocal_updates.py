"""Two ordinary domains update one another while both candidate startup hooks are gated."""
import json
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from oracles.ledger import query, snapshot
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {"id":"sdk_supervisor_reciprocal_updates", "title":"Reciprocal SDK rolling updates reach two startup gates and independently converge", "families":["C11"], "scope":"partial family sample", "platforms":["linux","windows"], "sources":["controller/lab.py","domains/python/probe.py","domains/python/reciprocal_update_probe.py","domains/python/observer_query_probe.py","oracles/ledger.py","scenarios/cases/candidate_startup_rejections.py","scenarios/cases/rolling_generation_contracts.py","scenarios/common.py"]}


def run(lab):
    root = lab.root
    scripts = Path(__file__).resolve().parents[2] / "domains/python"
    roles = ("recipa", "recipb")
    def spec(role, gen):
        return {"domain_id":role, "command":sys.executable,"working_dir":str(root),"args":[str(scripts / "reciprocal_update_probe.py"), role, gen],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False}
    def route(role):
        rc,reply = lab.ctl("handlers","--target",role + ".go","--json")
        assert rc == 0, reply
        hs = reply["data"]["handlers"]
        return hs[0] if hs else None
    def attach(role, definition, target):
        path=root/(role+".json");lab.save(path,definition)
        rc,reply=lab.ctl("attach","--spec",str(path));assert rc==0,reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers","--target",target,"--json")[1]["data"]["count"] == 1,role+" active")
        return reply["data"]["pid"]
    def health(role, label):
        x=require(lab.call(role+".go","Go",{"label":label}),"completed")
        body=x["data"]
        assert body["message_id"]==x["message_id"]
        actual=json.loads((root/f"{role}-{body['generation']}-health-{label}.json").read_bytes())
        assert actual==body
        return x
    lab.attach("worker0")
    attach("sampler",{"domain_id":"sampler","command":sys.executable,"working_dir":str(root),"args":[str(scripts/"observer_query_probe.py")],"env":{"PYTHONPATH":str(lab.sdk)},"auto_restart":False},"sampler.query")
    old={r:attach(r,spec(r,"old"),r+".go") for r in roles}
    old_routes={r:route(r)["instance_id"] for r in roles}
    before={r:health(r,"before") for r in roles}
    assert all(before[r]["data"]["pid"]==old[r] for r in roles)
    calls={}
    with ExitStack() as stack:
        for r in roles:
            other=next(x for x in roles if x!=r)
            path=root/(r+"-outer.json")
            out=stack.enter_context(path.open("wb"));err=stack.enter_context(path.with_suffix(".stderr").open("wb"))
            p=subprocess.Popen([str(lab.args.kernel),*lab.call_args(r+".go","Go",{"spec":spec(other,"new")})],cwd=root,env=lab.env,stdout=out,stderr=err,**({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
            calls[r]=(p,path)
            def cleanup(p=p):
                if p.poll() is None:p.kill();p.wait(timeout=5)
            stack.callback(cleanup)
        def armed():return all((root/(r+"-accepted.json")).exists() and (root/(r+"-candidate.json")).exists() for r in roles)
        wait_for(armed,"both peer-issued updates admitted and candidates gated",seconds=10)
        admissions={r:json.loads((root/(r+"-accepted.json")).read_bytes()) for r in roles}
        candidates={r:json.loads((root/(r+"-candidate.json")).read_bytes())["pid"] for r in roles}
        assert len(set(old.values())|set(candidates.values()))==4
        for r in roles:
            assert admissions[r]["source"]==r and admissions[r]["pid"]==old[r] and admissions[r]["target"]!=r
            assert route(r)["instance_id"]==old_routes[r] and has_running_pid(old[r]) and has_running_pid(candidates[r])
            assert calls[r][0].poll() is None
        peer=require(lab.echo("reciprocal-gated"),"completed")
        lab.save(root/"reciprocal-cut.json",{"admissions":admissions,"old":old,"old_routes":old_routes,"candidates":candidates,"peer":peer})
        (root/"release-reciprocal").touch(exist_ok=False)
        # Outer business callers can lose their original source during a successful rolling update.
        outer={}
        for r,(p,path) in calls.items():
            rc=p.wait(timeout=25);v=json.loads(path.read_bytes());outer[r]={"rc":rc,"reply":v}
            assert v["message_id"]==admissions[r]["outer"] and v["status"] in ("completed","execution_failed"),v
        after={}
        for r in roles:
            wait_for(lambda r=r: route(r) and route(r)["instance_id"]!=old_routes[r] and not has_running_pid(old[r]),r+" replacement",seconds=15)
            after[r]=health(r,"after")
            assert after[r]["data"]["pid"]==candidates[r] and after[r]["data"]["generation"]=="new"
        events={}
        for r in roles:
            key=admissions[r]["message_id"]
            require(lab.call("sampler.query","Query",{"label":r,"params":{"message_id":key}}),"completed")
            raw=json.loads((root/f"query-{r}.json").read_bytes())["events"]
            terminal=[e for e in raw if e["status"]=="completed"]
            assert len(terminal)==1,raw
            e=terminal[0];target=admissions[r]["target"]
            assert (e["message_id"],e["source_domain"],e["target"],e["message_type"])==(key,r,"kernel.supervisor","UpdateDomain")
            assert e["details"]["domain_id"]==target and e["details"]["status"]=="updated"
            assert (e["details"]["old_pid"],e["details"]["new_pid"])==(old[target],candidates[target])
            assert query(lab.db,"SELECT status FROM audit WHERE message_id=?",(key,))==[("completed",)]
            events[r]=e
        end=snapshot(lab.db);assert end["integrity"]==[("ok",)] and end["live"]==end["outbox"]==0
        lab.save(root/"reciprocal-outcomes.json",{"outer":outer,"after":after,"before":before,"events":events,"final_routes":{r:route(r)["instance_id"] for r in roles}})
    return {"two_independent_update_ids":True,"both_candidates_gated":True,"both_new_routes_serve":True,"old_pids_gone":True}
