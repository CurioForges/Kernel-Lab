"""Check nested references and same path owned by two fixture domains."""
import hashlib
import sys
import time
from pathlib import Path

from scenarios.common import require

CASE = {
    "id": "object_python_reference_roundtrip",
    "title": "Nested Python object references keep owners distinct across domains",
    "families": ["G04", "G08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_reference_probe.py", "scenarios/common.py"],
}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/object_reference_probe.py"
    for role in ("filesender", "filereceiver"):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        if rc:
            raise RuntimeError(f"fixture attach failed: {reply}")
        lab.names.add(role)
        end = time.monotonic() + 10
        while not lab.ctl("handlers", "--target", role + ".prepare", "--json")[1].get("data", {}).get("count"):
            if time.monotonic() >= end:
                raise RuntimeError("object fixture registration timed out")
            time.sleep(.05)

    def expected(role, contents):
        assert require(lab.call(role + ".prepare", "Prepare", {}), "completed")["data"] == {
            "size": len(contents), "owner": role}
        return {"owner": role, "path": "shared.bin", "size": len(contents),
                "sha256": hashlib.sha256(contents).hexdigest()}

    sender = expected("filesender", b"sender-file" * 900000)
    receiver = expected("filereceiver", b"receiver-file")
    actual = require(lab.call("filesender.transfer", "Transfer", {}), "completed")["data"]
    assert actual == {"remote": sender, "own": receiver}, actual
    def inspect(role, value):
        result = require(lab.call(role + ".inspect", "Inspect", {}), "completed")["data"]
        row = [role, "shared.bin", value["size"]]
        assert result == {"file": value, "index": row, "listed": [row]}, result

    inspect("filesender", sender)
    inspect("filereceiver", receiver)
    versions = [sender["sha256"]]
    for version, contents in enumerate((b"sender-second-version", b"sender-final"), 1):
        assert require(lab.call("filesender.replace", "Replace", {"version": version}), "completed")[
            "data"] == {"version": version}
        changed = {"owner": "filesender", "path": "shared.bin", "size": len(contents),
                   "sha256": hashlib.sha256(contents).hexdigest()}
        inspect("filesender", changed)
        inspect("filereceiver", receiver)
        actual = require(lab.call("filesender.transfer", "Transfer", {}), "completed")["data"]
        assert actual == {"remote": changed, "own": receiver}, actual
        versions.append(changed["sha256"])
    assert len(set(versions)) == 3
    return {"file_bytes": sender["size"], "nested_reference_resolved": True,
            "identical_virtual_paths_distinguished_by_owner": True, "sender_overwrites": 2,
            "sender_version_hashes": versions, "receiver_unchanged_after_each_overwrite": True,
            "only_one_listed_entry_per_owner": True}
