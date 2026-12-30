"""Match public C4 names with the independently read index and flat files."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_ordinary_names", "title": "Ordinary C4 names agree across SDK, index and files",
    "families": ["G04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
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
    target = owner + ".exercise"
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "names fixture registered")
    files = {"plain.bin": b"one", "reports/daily.bin": b"two-two", "reports/\u96ea-01.bin": b"three-three"}
    expected = {k: [owner, k, len(v), hashlib.sha256(v).hexdigest()] for k, v in files.items()}
    result = require(lab.call(target, "ObjectNames", {}), "completed")["data"]
    assert result["get_and_read"] == expected, result
    assert sorted(result["list"]) == sorted(v[:3] for v in expected.values()), result
    rows = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects WHERE owner=?", (owner,))
    assert sorted([list(r[:3]) for r in rows]) == sorted(v[:3] for v in expected.values()), rows
    root = (lab.root / "objects" / owner).resolve()
    physical = set()
    for r_owner, path, size, ident, index_path in rows:
        file = Path(index_path).resolve()
        assert file.parent == root and file.name == ident
        assert file.is_file() and file.read_bytes() == files[path]
        physical.add(file)
    assert len(physical) == 3 and set(root.iterdir()) == physical
    return {"public_name_classes": ["plain", "nested", "unicode_or_allowed_punctuation"],
            "unique_flat_files": len(physical), "matching_sdk_and_index": True}
