"""Deny and restore read access on one real C4 file in an unprivileged lab."""
import errno
import hashlib
from pathlib import Path
import os
import stat
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_read_permission",
    "title": "An unreadable C4 object preserves its index and works after permission restoration",
    "families": ["G06"], "scope": "partial family sample", "platforms": ["linux"],
    "sources": ["controller/lab.py", "domains/python/object_names_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    if os.geteuid() == 0:
        raise RuntimeError("run this native evidence case as an unprivileged account")
    owner = "objectnames"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_names_probe.py"
    spec = lab.root / "objectnames.json"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), owner], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add(owner)
    wait_for(lambda: lab.ctl("handlers", "--target", owner + ".inspect", "--json")[1].get("data", {}).get("count") == 1,
             "object inspection handler registered")
    require(lab.call(owner + ".exercise", "ObjectNames", {}), "completed")

    def index():
        return query(lab.db, "SELECT virtual_path,object_id,physical_path,size FROM objects "
                             "WHERE owner=? ORDER BY virtual_path", (owner,))

    def inspect(name):
        return lab.call(owner + ".inspect", "ObjectInspect", {"name": name})

    baseline = index()
    assert len(baseline) == 3
    root = (lab.root / "objects" / owner).resolve()
    files = {name: Path(path) for name, _, path, _ in baseline}
    assert all(file.resolve() == file and file.parent == root and file.name == obj_id
               and file.is_file() and not file.is_symlink() for name, obj_id, _, _ in baseline
               for file in [files[name]])
    assert set(root.iterdir()) == set(files.values())
    target = files["plain.bin"]
    mode = stat.S_IMODE(target.stat().st_mode)
    assert target.stat().st_uid == os.geteuid() and mode & stat.S_IRUSR
    before_bytes = {name: file.read_bytes() for name, file in files.items()}
    first = require(inspect("plain.bin"), "completed")
    assert first["data"]["status"] == "completed"
    assert first["data"]["sha256"] == hashlib.sha256(before_bytes["plain.bin"]).hexdigest()
    target.chmod(0)
    try:
        try:
            target.read_bytes()
        except PermissionError as exc:
            assert exc.errno == errno.EACCES
        else:
            raise AssertionError("fixture file is still readable")
        attempt = require(inspect("plain.bin"), "execution_failed")
        lab.save(lab.root / "permission-receipt.json", attempt)
        assert attempt["data"]["error"] == "handler_exception", attempt
        assert "[Errno 13] Permission denied" in attempt["data"]["reason"], attempt
        assert str(target) in attempt["data"]["reason"], attempt
        neighbor = require(inspect("reports/daily.bin"), "completed")
        assert neighbor["data"]["status"] == "completed"
        assert neighbor["data"]["sha256"] == hashlib.sha256(before_bytes["reports/daily.bin"]).hexdigest()
        assert index() == baseline and set(root.iterdir()) == set(files.values())
    finally:
        target.chmod(mode)
    after = require(inspect("plain.bin"), "completed")
    assert first["data"] == after["data"]
    assert index() == baseline and set(root.iterdir()) == set(files.values())
    assert all(file.read_bytes() == before_bytes[name] for name, file in files.items())
    return {"uid": os.geteuid(), "denied_errno": errno.EACCES,
            "attempt_id": attempt["message_id"], "attempt_status": attempt["status"],
            "before_id": first["message_id"], "after_id": after["message_id"],
            "neighbor_id": neighbor["message_id"], "same_index_and_bytes": True}
