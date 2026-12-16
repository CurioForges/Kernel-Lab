"""Temporarily remove one owned lab file while retaining the authoritative index."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_missing_file", "title": "A missing C4 file returns an error without dropping its index",
    "families": ["G06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_names_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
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
        return require(lab.call(owner + ".inspect", "ObjectInspect", {"name": name}), "completed")["data"]

    baseline = index()
    assert len(baseline) == 3
    raw = {name: (ident, physical, size) for name, ident, physical, size in baseline}
    root = (lab.root / "objects" / owner).resolve()
    files = {name: Path(row[1]).resolve() for name, row in raw.items()}
    assert all(file.parent == root and file.name == raw[name][0] and file.is_file() and not file.is_symlink()
               for name, file in files.items())
    assert len(set(files.values())) == 3 and set(root.iterdir()) == set(files.values())
    missing = "plain.bin"
    neighbors = {name: file.read_bytes() for name, file in files.items() if name != missing}
    target = files[missing]
    held = lab.root.resolve() / "held-object.bin"
    assert not held.exists() and not held.is_symlink()
    expected = {"status": "completed", "owner": owner, "path": missing, "size": 3,
                "sha256": hashlib.sha256(b"one").hexdigest(), "listed": sorted(raw)}
    assert target.read_bytes() == b"one" and inspect(missing) == expected
    target.rename(held)
    try:
        assert not target.exists() and held.read_bytes() == b"one"
        assert inspect(missing) == {"status": "execution_failed", "error": "object_file_missing",
                                    "listed": sorted(raw)}
        assert index() == baseline
        assert set(root.iterdir()) == set(files.values()) - {target}
        for name, data in neighbors.items():
            assert files[name].read_bytes() == data
            assert inspect(name) == {"status": "completed", "owner": owner, "path": name, "size": len(data),
                                     "sha256": hashlib.sha256(data).hexdigest(), "listed": sorted(raw)}
    finally:
        assert not target.exists() and not target.is_symlink()
        held.rename(target)
    assert inspect(missing) == expected and index() == baseline
    assert set(root.iterdir()) == set(files.values()) and all(
        files[name].read_bytes() == data for name, data in neighbors.items())
    return {"missing": "object_file_missing", "retained_index_entries": len(baseline),
            "neighboring_files_preserved": len(neighbors), "original_file_recovered": True}
