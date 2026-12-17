"""Assert invariant outcomes rather than imposing a cross-domain operation order."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from oracles.ledger import query, snapshot
from scenarios.common import require

CASE = {
    "id": "storage_concurrent_consistency", "title": "Concurrent patch, replace and independent IDs preserve complete records",
    "families": ["F03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_concurrent_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}
OWNERS = ("storagealpha", "storagebeta")
COUNT = 16


def run(lab):
    for role in OWNERS:
        path = lab.root / (role + ".json")
        script = Path(__file__).resolve().parents[2] / "domains/python/storage_concurrent_probe.py"
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, result = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"storage fixture failed to attach: {result}")
        lab.names.add(role)
        end = time.monotonic() + 10
        while not lab.ctl("handlers", "--target", role + ".exercise", "--json")[1].get("data", {}).get("count"):
            if time.monotonic() >= end:
                raise RuntimeError(f"storage fixture {role} did not register")
            time.sleep(.04)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {role: pool.submit(lab.call, role + ".exercise", "Exercise", {"count": COUNT}) for role in OWNERS}
        replies = {role: require(future.result(timeout=40), "completed")["data"] for role, future in pending.items()}

    def full_value(owner, version):
        return {"owner": owner, "version": version, "mirror": [owner, version], "nested": {"marker": version}}

    for owner, reply in replies.items():
        assert reply["receipts"] == 4 * COUNT
        expected = {"owner": owner, **{f"k{i:02d}": i for i in range(COUNT)}}
        assert reply["patched"] == expected, reply["patched"]
        assert len(reply["observed_readbacks"]) == COUNT
        for value in [reply["replaced"], *reply["observed_readbacks"]]:
            assert value["version"] in range(-1, COUNT)
            assert value == full_value(owner, value["version"]), value
        assert reply["replaced"]["version"] >= 0
        rows = query(lab.db, f"SELECT record_id,data FROM store_{owner} WHERE category='race'")
        assert len(rows) == COUNT + 2
        expected_rows = {"shared": expected, "replace": reply["replaced"],
                         **{f"record-{i:02d}": full_value(owner, i) for i in range(COUNT)}}
        assert {key: json.loads(value) for key, value in rows} == expected_rows, rows
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["outbox"] == ledger["live"] == 0
    return {"domains": len(OWNERS), "concurrent_operations_including_reads": len(OWNERS) * 4 * COUNT,
            "read_results_consistent": len(OWNERS) * COUNT, "independent_sql_checked": True}
