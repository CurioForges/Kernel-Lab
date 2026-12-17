"""Compare public get/list MIME metadata with a read-only index and physical bytes."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_metadata_types",
    "title": "Python C4 get/list infer MIME types within each owner namespace",
    "families": ["G01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_metadata_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
TYPES = {"sample.txt": "text/plain", "sample.PNG": "image/png",
         "sample.c4fixture": "application/octet-stream"}


def run(lab):
    roles = ("metadatafirst", "metadatasecond")
    fixture = Path(__file__).resolve().parents[2] / "domains/python/object_metadata_probe.py"
    for role in roles:
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                       "args": [str(fixture), role], "env": {"PYTHONPATH": str(lab.sdk)}})
        rc, result = lab.ctl("attach", "--spec", str(spec))
        if rc:
            raise RuntimeError(f"fixture attach failed: {result}")
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".exercise", "--json")[1].get(
            "data", {}).get("count") == 1, f"{role} metadata probe registered")

    samples, identities = [], set()
    for i, role in enumerate(roles):
        response = require(lab.call(role + ".exercise", "VerifyMetadata", {"variant": i}), "completed")
        assert response["message_id"]
        expected, public = [], response["data"]
        for key, file_type in TYPES.items():
            content = f"fixture metadata variant {i}\n".encode("ascii")
            want = [role, key, len(content), file_type]
            row, = query(lab.db,
                         "SELECT owner,virtual_path,size,file_type,object_id,physical_path FROM objects "
                         "WHERE owner=? AND virtual_path=?", (role, key))
            assert list(row[:4]) == want
            assert public["gets"][key] == want
            physical = Path(row[5]).resolve()
            assert physical.parent == (lab.root / "objects" / role).resolve() and physical.name == row[4]
            assert row[4] not in identities
            identities.add(row[4])
            assert physical.read_bytes() == content
            expected.append(want)
            samples.append({"owner": role, "path": key, "size": len(content), "type": file_type,
                            "sha256": hashlib.sha256(content).hexdigest(), "message_id": response["message_id"]})
        assert set(public["gets"]) == set(TYPES)
        assert sorted(public["list"]) == sorted(expected)
    assert len(query(lab.db, "SELECT object_id FROM objects")) == len(roles) * len(TYPES)
    assert len({s["message_id"] for s in samples}) == len(roles)
    return {"samples": samples, "get_and_list": True, "index_and_file_verified": True}
