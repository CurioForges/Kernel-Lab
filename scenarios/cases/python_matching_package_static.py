"""Prove a matching wheel is imported by a static preloaded fixture."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.cases.file_boot_effective_specs import running

CASE = {
    "id": "python_matching_package_static", "title": "Matching Python SDK wheel serves a static config boot",
    "families": ["L08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/file_boot_spec_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/file_boot_effective_specs.py"],
}
BOOTSTRAP = """
import hashlib, importlib.metadata, json, os, runpy, sys
from pathlib import Path
sdk, fixture, root = map(Path, sys.argv[1:4])
sys.path.insert(0, str(sdk))
import atelier_sdk
dist = importlib.metadata.distribution("atelier-sdk")
assert Path(atelier_sdk.__file__).resolve() == sdk / "atelier_sdk" / "__init__.py"
assert Path(dist.locate_file("")).resolve() == sdk
files = {p.relative_to(sdk).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
         for p in (sdk / "atelier_sdk").rglob("*.py")}
pending = root / "package-import.tmp"
pending.write_text(json.dumps({"pid":os.getpid(),"version":dist.version,"files":files}), encoding="utf-8")
pending.replace(root / "package-import.json")
sys.argv = [str(fixture), "order", str(root), "static"]
runpy.run_path(str(fixture), run_name="__main__")
"""


def run(lab):
    static = type(lab)(lab.args, lab.root / "static", lab.sdk)
    fixture = Path(__file__).resolve().parents[2] / "domains/python/file_boot_spec_probe.py"
    with zipfile.ZipFile(lab.args.wheel) as pkg:
        files = {n:hashlib.sha256(pkg.read(n)).hexdigest() for n in pkg.namelist()
                 if n.startswith("atelier_sdk/") and n.endswith(".py")}
    assert files
    config = static.root / "boot.json"
    spec = {"domain_id":"order","command":sys.executable,"working_dir":str(static.root),
            "args":["-I","-S","-c",BOOTSTRAP,str(lab.sdk),str(fixture),str(static.root)],
            "auto_restart":False}
    static.save(config, {"db_path":str(static.db),"project_root":str(static.root / "objects"),"domains":[spec]})
    flags = {"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {"start_new_session":True}
    with (static.root / "boot.log").open("wb") as log:
        static.p = subprocess.Popen([str(lab.args.kernel),"--config",str(config),"--headless"],
                                     cwd=static.root,env=static.env,stdout=log,stderr=log,**flags)
    pid = None
    try:
        deadline = time.monotonic() + 15
        marker = static.root / "order-startup.json"
        while not marker.is_file():
            assert static.p.poll() is None and time.monotonic() < deadline
            time.sleep(.05)
        startup = json.loads(marker.read_bytes())
        pid = startup["pid"]
        imported = json.loads((static.root / "package-import.json").read_bytes())
        assert imported == {"pid":pid,"version":"0.0.9","files":files}
        assert pid != static.p.pid and running(pid)
        args = static.call_args("order.inspect","Inspect",{"tag":"matching-static"})
        while True:
            rc, reply = static.cli(*args,timeout=5)
            if rc == 0:
                break
            assert static.p.poll() is None and time.monotonic() < deadline
            time.sleep(.05)
        terminal = require((rc,reply),"completed")
        mid = terminal["message_id"]
        route, = terminal["data"]["routes"]
        assert route["domain_id"]=="order" and route["status"]=="Active" and route["instance_id"]
        actual = {"name":"order","pid":pid,"tag":"matching-static","message_id":mid}
        assert terminal["data"]=={**actual,"routes":[route]}
        assert jsonl(static.root / "order-executions.jsonl")==[actual]
        assert query(static.db,"SELECT target,status FROM audit WHERE message_id=?",(mid,))==[("order.inspect","completed")]
        assert running(pid)
    finally:
        (static.root / "fixture-release").touch()
        try:
            if pid is not None:
                deadline = time.monotonic() + 8
                while running(pid):
                    assert time.monotonic() < deadline, "static fixture did not exit after release"
                    time.sleep(.05)
        finally:
            static.close()
    result = {"wheel_sha256":lab.args.wheel_sha256,"package":imported,"route":route,
              "receipt":terminal,"fixture_exit_observed":True,"kernel_cleanup_exit":static.p.returncode}
    lab.save(static.root / "static-package-witness.json",result)
    return result
