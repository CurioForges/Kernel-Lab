"""Check authorized owner updates against a same-name peer control."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query, snapshot
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_owner_write_admission",
    "title": "Authorized owner updates only its own same-name C4 object",
    "families": ["G03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_lifecycle_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
PRIMARY, PEER = "writeowner", "writepeer"
SIZE, NAME = 1024, "fixture-1024.bin"


def run(lab):
    probe = Path(__file__).resolve().parents[2] / "domains/python/object_lifecycle_probe.py"
    for owner in (PRIMARY, PEER):
        spec = lab.root / (owner + ".json")
        lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(probe), owner], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        if rc:
            raise RuntimeError(f"attach failed: {reply}")
        lab.names.add(owner)
        wait_for(lambda: lab.ctl("handlers", "--target", owner + ".exercise", "--json")[1]
                 .get("data", {}).get("count") == 1, "object handler readiness")

    def rows():
        return {row[0]: row for row in query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path "
                                              "FROM objects ORDER BY owner")}

    patterns = [bytes(range(256)) * 4, bytes(reversed(range(256))) * 4]
    completed = []
    for index, (owner, variant) in enumerate([(PEER, 1), (PRIMARY, 0), (PRIMARY, 1), (PRIMARY, 0)]):
        before = rows()
        reply = require(lab.call(owner + ".exercise", "ObjectExercise",
                                 {"size": SIZE, "variant": variant, "delete": False}), "completed")
        current = rows()
        data = reply["data"]
        digest = hashlib.sha256(patterns[variant]).hexdigest()
        prior_list = {NAME: SIZE} if owner in before else {}
        assert data == {"owner": owner, "size": SIZE, "sha256": digest,
                        "before": prior_list, "during": prior_list, "after": {NAME: SIZE}}, data
        row = current[owner]
        assert row[:3] == (owner, NAME, SIZE)
        physical = Path(row[4]).resolve()
        assert physical.parent == (lab.root / "objects" / owner).resolve() and physical.name == row[3]
        assert physical.read_bytes() == patterns[variant]
        if owner == PRIMARY:
            assert set(current) == {PRIMARY, PEER} and len({x[3] for x in current.values()}) == 2
            assert current[PEER] == before[PEER]
            assert Path(current[PEER][4]).read_bytes() == patterns[1]
            if PRIMARY in before:
                assert before[PRIMARY][3:] == row[3:]
        completed.append({"ordinal": index, "owner": owner, "receipt": reply["message_id"], "sha256": digest})
    assert len({row["receipt"] for row in completed}) == 4
    check = snapshot(lab.db)
    assert check["integrity"] == [("ok",)] and check["live"] == check["outbox"] == 0
    return {"writes": completed, "peer_index_and_bytes_unchanged": True,
            "two_distinct_owners": True, "writer_object_identity_stable": True}
