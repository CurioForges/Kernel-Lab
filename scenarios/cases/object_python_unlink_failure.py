"""Exercise recoverable unlink failure on a disposable owner-local test object."""
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_unlink_failure",
    "title": "An unlink error preserves a C4 entry until a successful retry",
    "families": ["G06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_unlink_probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    owner, name = "objectfault", "shared.bin"
    route = owner + ".exercise"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/object_unlink_probe.py"
    spec = lab.root / "unlink-probe.json"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), owner], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add(owner)
    wait_for(lambda: lab.ctl("handlers", "--target", route, "--json")[1].get("data", {}).get("count") == 1,
             "owner-local file fixture")

    def invoke(op):
        return lab.call(route, "OwnerObject", {"op": op})

    def indexed():
        return query(lab.db, "SELECT * FROM objects ORDER BY object_id")

    assert require(invoke("put"), "completed")["data"] == {"written": True}
    baseline = indexed()
    (ident, who, virtual, physical, *rest), = baseline
    root = lab.root.resolve() / "objects" / owner
    path = Path(physical)
    assert (who, virtual) == (owner, name)
    assert path == root / ident and path.resolve(strict=True) == path and not path.is_symlink()
    assert path.read_bytes() == owner.encode("ascii")
    held = lab.root.resolve() / "preserved.bin"
    assert not held.exists() and not held.is_symlink()
    path.rename(held)
    try:
        path.mkdir()
        marker = path / "fixture-marker.txt"
        marker.write_bytes(b"ordinary test fixture directory")
        failed = require(invoke("delete"), "completed")
        assert failed["data"]["status"] == "execution_failed" and failed["data"]["error"] == "object_unlink_failed" and failed["data"]["reason"], failed
        assert indexed() == baseline and marker.read_bytes() == b"ordinary test fixture directory"
        assert held.read_bytes() == owner.encode("ascii")
        lab.save(lab.root / "unlink-failure-index.json", {"before": baseline, "after": indexed(),
                                                        "failure_message": failed["message_id"]})
    finally:
        if path.is_dir() and not path.is_symlink():
            if (path / "fixture-marker.txt").is_file():
                (path / "fixture-marker.txt").unlink()
            path.rmdir()
        assert not path.exists() and not path.is_symlink()
        held.rename(path)
    read = require(invoke("read"), "completed")
    assert read["data"] == {"names": [name], "owner": owner, "path": name, "content": owner}
    deleted = require(invoke("delete"), "completed")
    assert deleted["data"] == {"deleted": True}, deleted
    assert not path.exists() and indexed() == []
    for row, status in ((failed, "completed"), (read, "completed"), (deleted, "completed")):
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (row["message_id"],)) == [(route, status)]
    return {"operation": "unlink", "failure": failed["message_id"],
            "read_after_restoration": read["message_id"], "retry": deleted["message_id"]}
