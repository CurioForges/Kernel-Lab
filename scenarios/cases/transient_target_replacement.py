"""Transient work must not replay into a replacement target on normal SDK sequence reuse."""
import json, subprocess, sys
from oracles.ledger import jsonl,query,snapshot
from scenarios.cases.delivery_policy_trajectories import attach,wait_for
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.recovery_fixture import state
from scenarios.common import require

CASE={"id":"transient_target_replacement","title":"Volatile and Ephemeral Started work never replays to a new target", "families":["C12"],"scope":"partial family sample","platforms":["windows","linux"],"sources":["controller/lab.py","domains/python/delivery_policy_probe.py","oracles/ledger.py","scenarios/recovery_fixture.py","scenarios/common.py","scenarios/cases/delivery_policy_trajectories.py","scenarios/cases/candidate_startup_rejections.py"]}

def run(lab):
    expected_entries=[]; expected_effects=[]; samples=[]; ids=set()
    def records(name):return jsonl(lab.root/(name+".jsonl"))
    def instance(role,method):
        rc,r=lab.ctl("handlers","--target",role+"."+method,"--json");assert rc==0,r
        row,=r["data"]["handlers"];return row["instance_id"]
    def pid(role):
        rc,r=lab.ctl("list");assert rc==0,r
        row,=[r for r in r["data"]["domains"] if r["domain_id"]==role];return row["pid"]
    def detach(role,method,old):
        rc,r=lab.ctl("detach",role);assert rc==0,r
        lab.names.remove(role)
        wait_for(lambda:not has_running_pid(old),"old owned worker gone")
        assert lab.ctl("handlers","--target",role+"."+method,"--json")[1]["data"]["count"]==0
    def submit(kind,label,interrupt):
        payload={"id":label,"kind":kind,"outcome":"success"}
        p=subprocess.Popen([str(lab.args.kernel),*lab.call_args("source.drive","Drive",payload)],cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,**({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
        try:
            mid=wait_for(lambda:next((r["id"] for r in records("submitted") if r["case"]==label),None),label+" sent")
            assert mid not in ids;ids.add(mid)
            wanted={"case":label,"id":mid,"kind":kind}
            wait_for(lambda:wanted in records("entries"),label+" entered")
            wait_for(lambda:any(r["message_id"]==mid and r["status"]=="started" for r in records("observed")),label+" Started")
            original=state(lab.db,mid);assert not any(original.values()) and wanted not in records("effects") and p.poll() is None
            expected_entries.append(wanted)
            lab.save(lab.root/(label+"-before.json"),{"id":mid,"entry":wanted,"persistent_state":original})
            if interrupt:
                detach("target","work",pid("target"))
            else:
                (lab.root/("release-"+label)).touch(exist_ok=False)
                expected_effects.append(wanted)
            raw,err=p.communicate(timeout=12); out=json.loads(raw);assert p.returncode==0 and out["status"]=="completed",out
            reply=out["data"]["result"];assert out["data"]["sent_id"]==reply["message_id"]==mid
            observed=[r for r in records("observed") if r["message_id"]==mid]
            assert [r["status"] for r in observed]==["sent","received","started",("execution_failed" if interrupt else "completed")],observed
            assert observed[-1]["data"]==reply["data"] and not any(state(lab.db,mid).values())
            if interrupt:assert reply["status"]=="execution_failed" and reply["data"]["execution_outcome"]=="unknown",reply
            else:assert reply["status"]=="completed" and reply["data"]=={"marker":label},reply
            assert records("entries")==expected_entries and records("effects")==expected_effects
            return {"id":mid,"logical_id":observed[-1]["logical_id"],"seq":observed[-1]["seq"],"outer":out}
        finally:
            if p.poll() is None:p.kill();p.communicate(timeout=5)
    for kind in ("Volatile","Ephemeral"):
        attach(lab,"target","work");attach(lab,"source","drive")
        t,s=instance("target","work"),instance("source","drive");tp,sp=pid("target"),pid("source")
        old=submit(kind,kind+"-old",True)
        detach("source","drive",sp)
        attach(lab,"target","work");attach(lab,"source","drive")
        nt,ns=instance("target","work"),instance("source","drive");assert t!=nt and s!=ns
        assert tp!=pid("target") and sp!=pid("source")
        fresh=submit(kind,kind+"-new",False)
        assert old["seq"]==fresh["seq"] and old["logical_id"]!=fresh["logical_id"]
        samples.append({"policy":kind,"old_target":t,"new_target":nt,"old_source":s,"new_source":ns,"old":old,"fresh":fresh})
        detach("source","drive",pid("source"));detach("target","work",pid("target"))
    assert all(not any(state(lab.db,mid).values()) for mid in ids)
    snap=snapshot(lab.db);assert snap["integrity"]==[("ok",)] and snap["live"]==snap["outbox"]==0
    lab.save(lab.root/"replacement-witness.json",samples)
    return {"policies":2,"old_not_replayed":2,"new_effects":2,"same_seq_per_policy":True}
