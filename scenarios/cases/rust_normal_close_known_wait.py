"""Observe the real Rust SDK known-ID waiter during its normal shutdown."""
import hashlib
import os
import shutil
import json
from pathlib import Path
import subprocess
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.source_disconnect import attach, eventually, route_count
from scenarios.cases.candidate_startup_rejections import has_running_pid
import time
from scenarios.common import require
from scenarios.cases.rust_crate_documented_example import CRATE_SHA, FROZEN_FILES
from pathlib import PurePosixPath
import tarfile
from scenarios.recovery_fixture import state

CASE = {
    "id":"rust_normal_close_known_wait", "title":"Rust normal SDK close terminates a known-ID waiter",
    "families":["L05"], "scope":"partial family sample", "platforms":["linux","windows"],
    "sources":["controller/lab.py","domains/rust_normal_close_known_probe.rs",
               "domains/python/disconnect_probe.py","oracles/ledger.py",
               "scenarios/cases/source_disconnect.py","scenarios/cases/candidate_startup_rejections.py",
               "scenarios/common.py","scenarios/recovery_fixture.py","scenarios/cases/rust_crate_documented_example.py"],
}

def run(lab):
    attach(lab,"target","finish","stable")
    crate = Path(os.environ["LAB_RUST_SDK_CRATE"]).resolve(strict=True)
    assert hashlib.sha256(crate.read_bytes()).hexdigest() == CRATE_SHA
    root = lab.root / "rust-consumer"
    root.mkdir()
    package = root / "atelier-sdk-0.0.9"
    with tarfile.open(crate, "r:gz") as archive:
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            assert member.isfile() and name.parts[0] == package.name and ".." not in name.parts
            dest = root.joinpath(*name.parts)
            assert dest.resolve().is_relative_to(package.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())
    for name, digest in FROZEN_FILES.items():
        assert hashlib.sha256((package / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest
    fixture = Path(__file__).resolve().parents[2] / "domains/rust_normal_close_known_probe.rs"
    (root / "src").mkdir()
    shutil.copyfile(fixture, root / "src/main.rs")
    (root / "Cargo.toml").write_text("""[package]
name = "qualification-rust-known-close"
version = "0.1.0"
edition = "2021"
[dependencies]
atelier-sdk = { path = "atelier-sdk-0.0.9" }
serde_json = "1"
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
""", encoding="utf-8")
    shutil.copyfile(package / "Cargo.lock", root / "Cargo.lock")
    env = {k:v for k,v in lab.env.items() if k not in ("RUSTFLAGS", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER")}
    cargo = shutil.which("cargo")
    assert cargo
    command = [cargo, "build", "--offline", "--message-format=json"]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=180)
    (root / "cargo.stdout").write_bytes(result.stdout)
    (root / "cargo.stderr").write_bytes(result.stderr)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    artifacts = [json.loads(line) for line in result.stdout.splitlines()]
    sdk = [x for x in artifacts if x.get("reason") == "compiler-artifact" and x.get("target",{}).get("name") == "atelier_sdk"]
    assert len(sdk) == 1 and Path(sdk[0]["manifest_path"]).resolve() == (package/"Cargo.toml").resolve(), sdk
    binary = next(Path(x["executable"]) for x in artifacts if x.get("reason")=="compiler-artifact" and x.get("executable"))
    lab.save(root/"build-witness.json", {"crate_sha256":CRATE_SHA,"source_sha256":hashlib.sha256(fixture.read_bytes()).hexdigest(),
              "binary":str(binary),"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),
              "lock_sha256":hashlib.sha256((root/"Cargo.lock").read_bytes()).hexdigest(),"command":command,
              "sdk_files":FROZEN_FILES})

    spec = lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":str(binary),"working_dir":str(lab.root),
                   "args":[],"env":{},"auto_restart":False})
    assert lab.ctl("attach","--spec",str(spec))[0]==0
    lab.names.add("source")
    eventually(lambda: route_count(lab,"source.once")==1,"source ready")
    proc=subprocess.Popen([str(lab.args.kernel),*lab.call_args("source.once","Once",{})],
                          cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    def read(name):
        p=lab.root/name
        return eventually(lambda:p.is_file() and json.loads(p.read_bytes()),name)
    try:
        t=read("timed-out.json")
        mid=t["id"]
        assert t["outcome"]=="local_timeout" and t["error_data"]=={"submitted":True} and t["error_message_id"] is None and [r["status"] for r in t["receipts"]]==["sent","received","started"]
        assert {r["id"] for r in t["receipts"]}=={mid}
        assert t["stats"]["results"]==t["baseline"]["results"]+1
        in_flight=state(lab.db,mid)
        assert [row[0] for row in in_flight["live"]]==["started"] and len(in_flight["outbox"])==1 and not in_flight["audit"]
        assert not (lab.root/"release-worker").exists() and not (lab.root/"target-stable-effect.jsonl").exists()
        assert proc.poll() is None and jsonl(lab.root/"target-stable-entered.jsonl")==[{"message_id":mid}]
        lab.save(lab.root/"before-release.json",in_flight)
        (lab.root/"release-worker").touch(exist_ok=False)
        retained=read("terminal-not-consumed.json")
        completed=state(lab.db,mid)
        assert not completed["live"] and not completed["outbox"]
        audit,=completed["audit"]
        assert audit[0]=="completed" and json.loads(audit[1])=={"effect":"done"}
        assert retained["id"]==mid and retained["receipts"][:-1]==t["receipts"]
        assert retained["receipts"][-1]=={"id":mid,"status":"completed","data":{"effect":"done"}}
        assert retained["stats"]["results"]==t["stats"]["results"] and proc.poll() is None
        assert not (lab.root/"retry-known-id").exists()
        lab.save(lab.root/"before-retry.json",completed)
        (lab.root/"retry-known-id").touch(exist_ok=False)
        out,err=proc.communicate(timeout=10)
        assert proc.returncode==0,(out,err)
        outer=json.loads(out)
        result=require((proc.returncode,outer),"completed")["data"]
        assert result==read("retried.json")
        assert result["id"]==result["result"]["message_id"]==mid
        assert result["result"]["status"]=="completed" and result["result"]["data"]=={"effect":"done"}
        assert result["receipts"]==retained["receipts"]
        assert result["stats"]["results"]==t["baseline"]["results"]
        assert state(lab.db,mid)==completed
        assert jsonl(lab.root/"target-stable-entered.jsonl")==jsonl(lab.root/"target-stable-effect.jsonl")==[{"message_id":mid}]
        assert query(lab.db,"SELECT message_id,status FROM audit WHERE target='target.finish'")==[(mid,"completed")]
        lab.save(lab.root/"outer-receipt.json",outer)
        return {"known_id":mid,"timed_out_then_retrieved":True,"target_exec_count":1,"result_slots":[t["baseline"]["results"],t["stats"]["results"],retained["stats"]["results"],result["stats"]["results"]]}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=5)

    spec = lab.root / "source.json"
    lab.save(spec, {"domain_id":"source","command":str(binary),"working_dir":str(lab.root),
                    "args":[],"env":{},"auto_restart":False})
    rc,attached=lab.ctl("attach","--spec",str(spec))
    assert rc==0,attached
    lab.names.add("source")
    source_pid=attached["data"]["pid"]
    eventually(lambda:route_count(lab,"source.submit")==1,"source ready")
    def read(name):
        path=lab.root/(name+".json")
        return eventually(lambda:path.is_file() and json.loads(path.read_bytes()),name,limit=8)

    outer=require(lab.call("source.submit","Submit",{}),"completed")
    mid=outer["data"]["id"]
    pending=read("wait-pending")
    assert pending["id"]==mid and pending["stats"]["results"]==1
    eventually(lambda:[r[0] for r in state(lab.db,mid)["live"]]==["started"],"known child Started")
    before=state(lab.db,mid)
    assert len(before["outbox"])==1 and not before["audit"]
    assert jsonl(lab.root/"target-stable-entered.jsonl")==[{"message_id":mid}]
    assert not (lab.root/"wait-ended.json").exists() and not (lab.root/"target-stable-effect.jsonl").exists()
    lab.save(lab.root/"before-close.json",{"state":before,"outer":outer,"source_pid":source_pid})
    t=time.monotonic()
    (lab.root/"go-close").touch(exist_ok=False)
    request,callback,observed,returned=(read(n) for n in ("close-request","close-callback","close-observed","run-return"))
    assert [r["status"] for r in request["stages"]]==["sent","received","started"] and all(r["id"]==mid for r in request["stages"])
    eventually(lambda:not has_running_pid(source_pid) and route_count(lab,"source.submit")==0,"source normal exit",limit=8)
    elapsed=time.monotonic()-t
    lab.names.discard("source")
    still=state(lab.db,mid)
    assert still==before and not (lab.root/"target-stable-effect.jsonl").exists()
    ended=read("wait-ended") if observed["waiter_reported"] else None
    lab.save(lab.root/"close-observation.json",{"request":request,"callback":callback,"observed":observed,
              "returned":returned,"ended":ended,"elapsed_s":elapsed,"peer_state":still})
    (lab.root/"release-worker").touch(exist_ok=False)
    rows=eventually(lambda:state(lab.db,mid)["audit"],"independent peer completion")
    assert len(rows)==1 and rows[0][0]=="completed" and json.loads(rows[0][1])=={"effect":"done"}
    tail=require(lab.call("target.finish","Finish",{}),"completed")
    assert jsonl(lab.root/"target-stable-effect.jsonl")==[{"message_id":mid},{"message_id":tail["message_id"]}]
    assert len(query(lab.db,"SELECT message_id FROM audit"))==3
    lab.save(lab.root/"peer-authority.json",{"child":mid,"state":state(lab.db,mid),"control":tail})
    assert elapsed<=5 and ended and ended["id"]==mid and ended["kind"]=="sdk_error" and ended["status"]=="transport_closed",ended
    assert request["stats"]["results"]==1 and callback["stats"]["results"]==returned["stats"]["results"]==0
    return {"wait":"transport_closed","peer_completed":True,"independent_control":tail["message_id"],"elapsed_s":elapsed}
