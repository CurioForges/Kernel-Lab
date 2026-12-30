"""Confirm that Python SDK replacement preserves the physical C4 object identity."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_replacement_identity", "title": "Python C4 replacement retains the same physical object",
    "families": ["G01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_names_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    owner, name = "objectnames", "plain.bin"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_names_probe.py"
    spec = lab.root / "objectnames.json"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), owner], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add(owner)
    target = owner + ".replace"
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "replacement fixture registered")
    root = (lab.root / "objects" / owner).resolve()
    phases = []
    with (lab.root / "physical-snapshots.bin").open("xb") as captures:
        for text in ("alpha", "beta-replacement", "z"):
            payload = text.encode("ascii")
            reply = require(lab.call(target, "ObjectReplace", {"text": text}), "completed")
            digest = hashlib.sha256(payload).hexdigest()
            (ident, file_name, size), = query(lab.db, "SELECT object_id,physical_path,size FROM objects "
                                           "WHERE owner=? AND virtual_path=?", (owner, name))
            file = Path(file_name).resolve()
            assert file.parent == root and file.name == ident and not Path(file_name).is_symlink()
            assert list(root.iterdir()) == [file]
            captured = file.read_bytes()
            assert captured == payload and size == len(payload)
            assert reply["data"] == {"path": name, "size": size, "sha256": digest}
            if phases:
                assert (ident, str(file)) == (phases[0]["id"], phases[0]["physical_path"])
            captures.write(captured + b"\n")
            phases.append(dict(id=ident, physical_path=str(file), size=size, sha256=digest,
                               message_id=reply["message_id"]))
    lab.save(lab.root / "replacement-phases.json", phases)
    return {"snapshots": len(phases), "one_physical_identity": True}
