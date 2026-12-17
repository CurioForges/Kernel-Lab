"""Install the pinned Node SDK archive offline and execute its unchanged README example."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from oracles.ledger import query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "node_tgz_documented_example", "title": "Verified Node SDK archive executes its documented order example",
    "families": ["L08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/nodejs/documented_order_example.cjs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
TGZ_SHA = "79a405e29140d6f5e8dcc8ba0bb7c6fa029889a5f0fd9cb2be68c75bd9ebaad6"
EXAMPLE_SHA = "1912c2e9223a823dfa3b92dc8882a2ad9d77c7765064240f8269da266b83c45d"
PROBE = """
const fs = require("node:fs");
const crypto = require("node:crypto");
const path = require("node:path");
const resolved = fs.realpathSync(require.resolve("atelier-sdk"));
const expected = path.join(fs.realpathSync("."), "node_modules", "atelier-sdk", "index.js");
if (resolved !== expected) throw Error("SDK resolved outside the fresh installation");
const distribution = JSON.parse(fs.readFileSync(path.join(path.dirname(resolved), "package.json")));
if (typeof require("atelier-sdk").AtelierDomain !== "function") throw Error("AtelierDomain not exported");
console.log(JSON.stringify({
  version: distribution.version,
  module_sha: crypto.createHash("sha256").update(fs.readFileSync(resolved)).digest("hex"),
}));
"""


def run(lab):
    tgz = Path(os.environ["LAB_NODE_SDK_TGZ"]).resolve(strict=True)
    assert hashlib.sha256(tgz.read_bytes()).hexdigest() == TGZ_SHA
    with tarfile.open(tgz, "r:gz") as pkg:
        module_sha = hashlib.sha256(pkg.extractfile("package/index.js").read()).hexdigest()
    fixture = Path(__file__).resolve().parents[2] / "domains/nodejs/documented_order_example.cjs"
    sample = fixture.read_text(encoding="utf-8").encode("utf-8")
    assert hashlib.sha256(sample).hexdigest() == EXAMPLE_SHA
    root = lab.root / "node-example"
    root.mkdir()
    entry = root / "order.cjs"
    entry.write_bytes(sample)
    (root / "package.json").write_text('{"name":"qualification-fixture","version":"1.0.0","private":true}', encoding="utf-8")
    npmrc = root / "empty-npmrc"
    npmrc.touch()
    global_npmrc = root / "empty-global-npmrc"
    global_npmrc.touch()
    node = shutil.which("node")
    assert node, "Node is required on this qualification host"
    if os.name == "nt":
        npm_cli = Path(node).parent / "node_modules/npm/bin/npm-cli.js"
        assert npm_cli.is_file(), "npm bundled with native Node is required"
        npm = [node, str(npm_cli)]
    else:
        npm_path = shutil.which("npm")
        assert npm_path, "npm is required on this qualification host"
        npm = [npm_path]
    overrides = {"NODE_OPTIONS": "", "NODE_PATH": ""}
    env = {k: v for k, v in lab.env.items() if not k.lower().startswith(("npm_config_", "node_"))}
    installation = subprocess.run([*npm, "install", "--offline", "--ignore-scripts", "--no-audit", "--no-fund",
                    "--no-package-lock", "--cache", str(root / "cache"), "--userconfig", str(npmrc),
                    "--globalconfig", str(global_npmrc), str(tgz)], cwd=root, env=env,
                   capture_output=True, text=True, timeout=45)
    if installation.returncode:
        raise RuntimeError(f"offline npm install failed: {installation.stderr}")
    args = ["--no-global-search-paths"]
    probe = subprocess.run([node, *args, "-e", PROBE], cwd=root, env=env, capture_output=True,
                           text=True, check=True, timeout=10)
    observed = json.loads(probe.stdout)
    assert observed == {"version": "0.0.9", "module_sha": module_sha}, observed
    spec = lab.root / "documented-node-order.json"
    lab.save(spec, {"domain_id": "order", "command": node, "working_dir": str(root),
                    "args": [*args, str(entry)], "env": overrides, "auto_restart": False})
    code, reply = lab.ctl("attach", "--spec", str(spec))
    assert code == 0, reply
    lab.names.add("order")
    wait_for(lambda: lab.ctl("handlers", "--target", "order.create", "--json")[1]
             .get("data", {}).get("count") == 1, "documented Node handler ready")
    message = {"id": "demo-1"}
    receipt = require(lab.call("order.create", "CreateOrder", message), "completed")
    assert receipt["data"] == {"ok": True}, receipt
    rows = query(lab.db, "SELECT record_id,category,data FROM store_order")
    assert len(rows) == 1 and (*rows[0][:2], json.loads(rows[0][2])) == ("demo-1", "sales_order", message), rows
    audit = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (receipt["message_id"],))
    assert len(audit) == 1 and (*audit[0][:2], json.loads(audit[0][2])) == ("order.create", "completed", {"ok": True}), audit
    return {"distribution_version": observed["version"], "installed_module_sha256": module_sha,
            "tgz_sha256": TGZ_SHA, "readme_example_sha256": EXAMPLE_SHA,
            "independently_observed_business_records": 1, "independently_observed_terminal_receipts": 1}
