"""Roll a genuine, previously verified release-crate consumer to a new generation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.file_boot_effective_specs import running

CASE = {
    "id": "rust_matching_package_rolling", "title": "Matching released Rust package remains compatible through rolling update",
    "families": ["L08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "scenarios/common.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/cases/file_boot_effective_specs.py",
                "scenarios/cases/rust_crate_documented_example.py", "domains/rust_documented_order_example.rs"],
}
BINARY_SHA = {
    "win32": "8ab86c4ca2896f5a508b792dea4b6a06c09c29c8b439f8ec5c2a8c6dd64e79b4",
    "linux": "6fc70028ce0f56001e9f387859c24567b37e22b65ffc243da352e993f441f46f",
}


def run(lab):
    verified = Path(os.environ["LAB_RUST_RELEASE_CONSUMER"]).resolve(strict=True)
    expected = BINARY_SHA[sys.platform]
    assert hashlib.sha256(verified.read_bytes()).hexdigest() == expected
    specs = []
    for gen in ("old", "new"):
        root = lab.root / gen
        root.mkdir()
        binary = root / verified.name
        shutil.copyfile(verified, binary)
        binary.chmod(0o755)
        assert hashlib.sha256(binary.read_bytes()).hexdigest() == expected
        spec = lab.root / (gen + "-spec.json")
        lab.save(spec, {"domain_id":"order", "command":str(binary), "working_dir":str(root),
                        "auto_restart":False})
        specs.append(str(spec))
    rc, reply = lab.ctl("attach", "--spec", specs[0])
    assert rc == 0, reply
    lab.names.add("order")
    wait_for(lambda: lab.ctl("handlers", "--target", "order.echo", "--json")[1].get("data",{}).get("count") == 1, "old release package registered")
    def serving():
        rc, domains = lab.ctl("list")
        assert rc == 0, domains
        domain, = [x for x in domains["data"]["domains"] if x["domain_id"] == "order"]
        rc, catalog = lab.ctl("handlers", "--target", "order.echo", "--json")
        assert rc == 0, catalog
        route, = catalog["data"]["handlers"]
        assert route["status"] == "active" and route["target"] == "order.echo" and domain["pid"] > 0
        return {"pid":domain["pid"], "instance_id":route["instance_id"], "route":route}
    def echo(text):
        p = {"text":text}
        r = require(lab.call("order.echo","echo",p), "completed")
        assert r["data"] == {"echo":p}
        a = query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(r["message_id"],))
        assert len(a)==1 and (*a[0][:2],json.loads(a[0][2]))==("order.echo","completed",r["data"])
        return r
    old=serving()
    assert running(old["pid"])
    first=echo("before")
    rc, update=lab.ctl("update","order","--spec",specs[1])
    assert rc==0,update
    new=serving()
    assert new["pid"]!=old["pid"] and new["instance_id"]!=old["instance_id"]
    assert update["data"]["instance_id"]==new["instance_id"] and running(new["pid"])
    assert {k:v for k,v in old["route"].items() if k!="instance_id"}=={k:v for k,v in new["route"].items() if k!="instance_id"}
    wait_for(lambda:not running(old["pid"]),"old package process retired")
    second=echo("after")
    assert first["message_id"]!=second["message_id"]
    evidence={"binary_sha256":expected,"old":old,"new":new,"update":update,"old_process_exited":True,"receipts":[first,second]}
    lab.save(lab.root/"package-rolling.json",evidence)
    return evidence
