"""Run the pinned README sample from the verified Python wheel installation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from oracles.ledger import query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "python_wheel_documented_example", "title": "Verified Python wheel executes its documented order example",
    "families": ["L08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/documented_order_example.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}

# Source: SDK README minimum example at frozen kernel ab9780cb.
EXAMPLE_SHA = "a404d8aa36b76d2f513e09136c8f53cea3930dc8cd0876039fecec17ecd643e0"
MODULE = "atelier_sdk/__init__.py"
BOOTSTRAP = """
import hashlib, importlib.metadata, json, runpy, sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
import atelier_sdk
module = Path(atelier_sdk.__file__).resolve()
assert module == root / "atelier_sdk" / "__init__.py", module
dist = importlib.metadata.distribution("atelier-sdk")
assert Path(dist.locate_file("")).resolve() == root
print(json.dumps(dict(version=dist.version, module_sha=hashlib.sha256(module.read_bytes()).hexdigest())),
      flush=True)
if len(sys.argv) == 3:
    runpy.run_path(sys.argv[2], run_name="__main__")
"""


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/documented_order_example.py"
    assert hashlib.sha256(fixture.read_text(encoding="utf-8").encode()).hexdigest() == EXAMPLE_SHA
    assert hashlib.sha256(lab.args.wheel.read_bytes()).hexdigest() == lab.args.wheel_sha256.lower()
    with zipfile.ZipFile(lab.args.wheel) as pkg:
        module_sha = hashlib.sha256(pkg.read(MODULE)).hexdigest()
    # -I -S excludes PYTHONPATH, user site and global site; use only controller's fresh wheel target.
    args = ["-I", "-S", "-c", BOOTSTRAP, str(lab.sdk)]
    probe = subprocess.run([sys.executable, *args], cwd=lab.root, env=lab.env, capture_output=True,
                           text=True, check=True, timeout=10)
    observed = json.loads(probe.stdout)
    assert observed == {"version": "0.0.9", "module_sha": module_sha}, observed
    spec = lab.root / "documented-order.json"
    lab.save(spec, {"domain_id": "order", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [*args, str(fixture)], "auto_restart": False})
    code, reply = lab.ctl("attach", "--spec", str(spec))
    assert code == 0, reply
    lab.names.add("order")
    wait_for(lambda: lab.ctl("handlers", "--target", "order.create", "--json")[1]
             .get("data", {}).get("count") == 1, "published sample handler ready")
    message = {"id": "demo-1"}
    receipt = require(lab.call("order.create", "CreateOrder", message), "completed")
    assert receipt["data"] == {"ok": True}, receipt
    rows = query(lab.db, "SELECT record_id,category,data FROM store_order")
    assert len(rows) == 1 and (*rows[0][:2], json.loads(rows[0][2])) == ("demo-1", "sales_order", message), rows
    audit = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (receipt["message_id"],))
    assert len(audit) == 1 and (*audit[0][:2], json.loads(audit[0][2])) == ("order.create", "completed", {"ok": True}), audit
    return {"distribution_version": observed["version"], "installed_module_sha256": module_sha,
            "readme_example_sha256": EXAMPLE_SHA, "independently_observed_business_records": 1,
            "independently_observed_terminal_receipts": 1}
