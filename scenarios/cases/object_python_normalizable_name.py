"""Verify ordinary C4 path normalization with the native Python SDK and index."""
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_normalizable_name", "title": "Ordinary alternate C4 spelling has one canonical entry",
    "families": ["G04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_normalization_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    owner, target = "pathnames", "pathnames.roundtrip"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_normalization_probe.py"
    spec = lab.root / "pathnames.json"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script)], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add(owner)
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "C4 spelling fixture registered")
    result = require(lab.call(target, "PathRoundtrip", {}), "completed")
    data = result["data"]
    payload = b"native path normalization"
    assert data["contents"] == [payload.decode()] * 2
    row, = query(lab.db, "SELECT object_id,owner,virtual_path,size,physical_path FROM objects WHERE owner=?", (owner,))
    ident, actual_owner, name, size, indexed_path = row
    assert (actual_owner, name, size) == (owner, "reports/daily.bin", len(payload))
    assert data["explicit_get"] == data["list"][0] and len(data["list"]) == 1
    assert data["explicit_get"] == dict(owner=owner, virtual_path=name, size=size)
    path = Path(indexed_path).resolve()
    root = (lab.root / "objects" / owner).resolve()
    assert path.parent == root and path.name == ident and list(root.iterdir()) == [path]
    assert path.read_bytes() == payload
    return {"canonical_path": name, "distinct_index_entries": 1,
            "identical_reads": True, "message_id": result["message_id"]}
