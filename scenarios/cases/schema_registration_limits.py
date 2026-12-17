"""Verify acceptance and safe refusal at the public JSON Schema profile boundaries."""
import sys
import time
from pathlib import Path

from scenarios.common import require

CASE = {
    "id": "schema_registration_limits", "title": "Schema size, depth, expansion and references",
    "families": ["B04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/schema_limits_probe.py",
                "domains/python/registration_limits_probe.py", "scenarios/common.py"],
}

ACCEPTED = {"bytes_16383", "bytes_16384", "depth_31", "depth_32", "nodes_511", "nodes_512", "local_ref"}
REJECTED = {"bytes_16385", "depth_33", "nodes_513", "recursive_ref", "dynamic_ref", "nested_id"}


def run(lab):
    path = lab.root / "schema-profile.json"
    script = Path(__file__).resolve().parents[2] / "domains/python/schema_limits_probe.py"
    lab.save(path, {"domain_id": "schemaprofile", "command": sys.executable, "working_dir": str(lab.root),
                   "args": [str(script), "schemaprofile"], "env": {"PYTHONPATH": str(lab.sdk)},
                   "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"schema fixture attach failed: {reply}")
    lab.names.add("schemaprofile")
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        rc, reply = lab.ctl("handlers", "--target", "schemaprofile.check", "--json")
        if rc == 0 and reply["data"]["count"] == 1:
            break
        time.sleep(0.04)
    else:
        raise RuntimeError("schema fixture did not register")
    result = require(lab.call("schemaprofile.check", "Check", {}), "completed")["data"]
    checks = result["checks"]
    lab.save(lab.root / "schema-profile-checks.json", checks)
    assert len(checks) == len(ACCEPTED | REJECTED) and {r["label"] for r in checks} == ACCEPTED | REJECTED, checks
    for row in checks:
        label = row["label"]
        target = f"schemaprofile.{label}"
        if label.startswith("bytes_"):
            assert row["schema_bytes"] == int(label.split("_")[1]), row
        if label in ACCEPTED:
            assert row["status"] == "completed" and row["routes"] == [target], row
            assert row["details"]["registered_routes"] == [target], row
        else:
            assert row["status"] == "contract_invalid" and row["routes"] == [], row
            d = row["details"]
            assert (d["error"], d["target"], d["message_type"], d["field"]) == (
                "unsupported_handler_schema", target, "Probe", "data_schema"), row
    rc, after = lab.ctl("handlers", "--domain", "schemaprofile", "--view", "directory", "--json")
    assert rc == 0 and set(after["data"]["routes"]) == {
        f"schemaprofile.{name}" for name in ACCEPTED | {"check"}}, after
    return {"checked": len(checks), "accepted": sorted(ACCEPTED), "rejected": sorted(REJECTED)}
