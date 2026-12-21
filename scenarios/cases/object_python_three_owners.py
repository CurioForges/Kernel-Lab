"""Resolve the same virtual path for two senders and the receiving owner."""
import hashlib
import json
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_three_owners",
    "title": "Independent C4 owners with the same path resolve without shadowing",
    "families": ["G08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_three_owners_probe.py",
                "oracles/ledger.py", "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    roles = ("c4source", "c4independent", "c4destination")
    name = "shared.bin"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_three_owners_probe.py"
    expected = {}
    for role in roles:
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".prepare", "--json")[1]
                 .get("data", {}).get("count") == 1, role + " Ready")
        content = ("bytes:" + role).encode("ascii")
        expected[role] = {"owner": role, "path": name, "size": len(content),
                          "sha256": hashlib.sha256(content).hexdigest()}
        assert require(lab.call(role + ".prepare", "Prepare", {}), "completed")["data"] == expected[role]

    def snapshot():
        rows = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects ORDER BY owner")
        assert len(rows) == len({row[3] for row in rows}) == 3
        assert {row[0] for row in rows} == set(roles)
        for role, path, size, ident, physical in rows:
            f = Path(physical).resolve()
            assert f == (lab.root / "objects" / role / ident).resolve()
            assert (path, size) == (name, expected[role]["size"])
            assert f.read_bytes() == ("bytes:" + role).encode("ascii")
        return rows

    initial = snapshot()
    mids = []
    for role in (roles[0], roles[1], roles[0]):
        outer = require(lab.call(role + ".transfer", "Transfer", {}), "completed")["data"]
        mid = outer["sent_id"]
        reply = outer["result"]
        expected_result = {"remote": expected[role], "own": expected[roles[2]]}
        assert (reply["message_id"], reply["status"], reply["data"]) == (mid, "completed", expected_result)
        [(target, status, raw)] = query(lab.db, "SELECT target,status,data FROM audit WHERE message_id=?", (mid,))
        assert (target, status, json.loads(raw)) == ("c4destination.receive", "completed", expected_result)
        assert snapshot() == initial
        mids.append(mid)
    assert len(set(mids)) == 3
    return {"order": [roles[0], roles[1], roles[0]], "owner_digests": expected, "message_ids": mids}
