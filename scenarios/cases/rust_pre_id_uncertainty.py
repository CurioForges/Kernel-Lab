"""Explicit Rust send uncertainty after enqueue, before the first authoritative ID."""
from contextlib import closing
import sqlite3
from scenarios.cases.main_writer_lock_control import competing_writer
from pathlib import Path
import hashlib
import os
import shutil
import json
import subprocess
import tarfile
from pathlib import PurePosixPath
from scenarios.cases.rust_crate_documented_example import CRATE_SHA, FROZEN_FILES

from oracles.ledger import query, executions, snapshot
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "rust_pre_id_uncertainty", "title": "Rust SDK explicit uncertainty before first message ID",
    "families": ["L02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/rust_pre_id_uncertainty_probe.rs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/cases/rust_crate_documented_example.py", "scenarios/cases/main_writer_lock_control.py", "domains/python/probe.py"],
}


def run(lab):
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
    fixture = Path(__file__).resolve().parents[2] / "domains/rust_pre_id_uncertainty_probe.rs"
    (root / "src").mkdir()
    shutil.copyfile(fixture, root / "src/main.rs")
    (root / "Cargo.toml").write_text("""[package]
name = "qualification-rust-pre-id"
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


    lab.attach("worker0")
    spec=lab.root/"source.json"
    lab.save(spec,{"domain_id":"source","command":str(binary),"working_dir":str(lab.root),
                   "args":[],"env":{},"auto_restart":False})
    rc,out=lab.ctl("attach","--spec",str(spec)); assert rc==0,out
    lab.names.add("source")
    wait_for(lambda:lab.ctl("handlers","--target","source.ready","--json")[1].get("data",{}).get("count")==1,"source ready")
    ready=require(lab.call("source.ready","Ready",{}),"completed")
    before=require(lab.echo("rust-uncertain-before"),"completed")
    def read(name):
        file=lab.root/(name+".json")
        return wait_for(lambda:file.is_file() and json.loads(file.read_bytes()),name)
    def counts():
        return [query(lab.db,"SELECT count(*) FROM "+table)[0][0] for table in ("messages","kernel_outbox")]
    assert counts()==[0,0]
    with closing(sqlite3.connect(lab.db,timeout=5,isolation_level=None)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        try:
            assert competing_writer(lab.db,True)=="SQLITE_BUSY"
            (lab.root/"go-timeout").touch(exist_ok=False)
            cut=read("local-timeout")
            assert (cut["status"],cut["data"],cut["message_id"],cut["receipts"])==("local_timeout",{"submitted":True},None,[])
            assert cut["baseline"]=={"pending":0,"results":0,"orphans":0,"transport_closed":False}
            assert cut["slots"]=={"pending":0,"results":0,"orphans":1,"transport_closed":False}
            assert counts()==[0,0] and [r["id"] for r in executions(lab.root)]==["rust-uncertain-before"]
            assert competing_writer(lab.db,True)=="SQLITE_BUSY"
            lab.save(lab.root/"independent-cut.json",{"cut":cut,"counts":[0,0],"target_entries":0,"writer":"SQLITE_BUSY"})
        finally:
            lock.execute("ROLLBACK")
    done=read("finished")
    id=done["id"]; result=done["result"]; rows=done["receipts"]
    assert result["message_id"]==id and result["status"]=="completed"
    assert result["data"]=={"role":"worker0","generation":"old","id":"rust-uncertain"}
    assert [r["status"] for r in rows]==["sent","received","started","completed"]
    assert all(r["message_id"]==id and r["seq"]==rows[0]["seq"] and r["logical_id"]==rows[0]["logical_id"] for r in rows)
    assert done["slots"]=={"pending":0,"results":0,"orphans":0,"transport_closed":False}
    after=require(lab.echo("rust-uncertain-after"),"completed")
    entries=executions(lab.root)
    assert [r["id"] for r in entries]==["rust-uncertain-before","rust-uncertain","rust-uncertain-after"]
    assert [r["message_id"] for r in entries]==[before["message_id"],id,after["message_id"]]
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit")
    assert len(audit)==4 and {r[0] for r in audit}=={ready["message_id"],before["message_id"],id,after["message_id"]}
    assert next((r[2],json.loads(r[3])) for r in audit if r[0]==id)==("completed",result["data"])
    final=snapshot(lab.db);assert final["integrity"]==[("ok",)] and final["live"]==final["outbox"]==0
    lab.save(lab.root/"verified-terminal.json",{"result":result,"actual_effects":entries,"snapshot":final})
    return {"outcome":"local_timeout","submitted":True,"id_before_timeout":False,"original_target_executions":1,"receipt_count":4}
