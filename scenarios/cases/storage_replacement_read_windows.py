"""Assert committed generations using measured public SDK client intervals."""
import itertools
import json
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require

CASE = {
    "id": "storage_replacement_read_windows",
    "title": "Complete replacement records before, during and after overlapping SDK requests",
    "families": ["F03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_read_window_probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def model(i):
    return {"body": [str(i), "row-" + str(i)], "nested": {"inverse": -i}, "revision": i}


def run(lab):
    role = "readwindow"
    spec = lab.root / "readwindow.json"
    trace = lab.root / "readwindow-trace.jsonl"
    probe = Path(__file__).resolve().parents[2] / "domains/python/storage_read_window_probe.py"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(probe), role, str(trace)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"could not attach read-window fixture: {reply}")
    lab.names.add(role)
    deadline = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", role + ".window", "--json")[1].get("data", {}).get("count"):
        if time.monotonic() >= deadline:
            raise RuntimeError("read-window fixture did not register")
        time.sleep(.04)
    outer = require(lab.call(role + ".window", "ReadWindow", {}), "completed")["data"]
    rows = jsonl(trace)
    assert len(rows) == outer["operations"] == 75
    ids = [r["receipt"]["message_id"] for r in rows]
    assert ids == outer["message_ids"] and len(set(ids)) == len(ids)
    assert all(r["receipt"]["status"] == "completed" and 0 <= r["start_ns"] < r["end_ns"] for r in rows)
    seed, before, *mixed, after = rows
    assert (seed["phase"], before["phase"], after["phase"]) == ("seed", "before", "after")
    assert seed["receipt"]["data"]["inserted"] is True and seed["end_ns"] <= before["start_ns"]
    writes = [r for r in mixed if r["phase"] == "write"]
    reads = [r for r in mixed if r["phase"] == "sample"]
    assert len(writes) == 48 and len(reads) == 24
    assert {w["version"] for w in writes} == set(range(48))
    assert before["end_ns"] <= min(w["start_ns"] for w in writes)
    assert max(w["end_ns"] for w in writes) <= after["start_ns"]
    for w in writes:
        assert w["receipt"]["data"]["data"] == model(w["version"])

    def read(row):
        d = row["receipt"]["data"]
        assert d["count"] == len(d["items"]) == 1
        item, = d["items"]
        assert item["record_id"] == "observed"
        observed = item["data"]
        assert observed == model(observed["revision"])
        return observed

    assert read(before) == model(-1)
    overlaps = []
    for r in reads:
        revision = read(r)["revision"]
        if revision == -1:
            assert all(w["end_ns"] > r["start_ns"] for w in writes)
        else:
            assert any(w["version"] == revision and w["start_ns"] < r["end_ns"] for w in writes)
        for a, b in itertools.combinations(writes, 2):
            start = max(a["start_ns"], b["start_ns"], r["start_ns"])
            end = min(a["end_ns"], b["end_ns"], r["end_ns"])
            if start < end:
                overlaps.append({"read": r["receipt"]["message_id"],
                                 "writes": [a["receipt"]["message_id"], b["receipt"]["message_id"]],
                                 "shared_interval_ns": [start, end], "revision": revision})
                break
    assert overlaps, "no measured read interval overlapping two write intervals"
    final = read(after)
    assert final["revision"] in range(48)
    db_row, = query(lab.db, "SELECT record_id,data FROM store_readwindow")
    assert db_row[0] == "observed" and json.loads(db_row[1]) == final
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["outbox"] == ledger["live"] == 0
    return {"writes": 48, "sample_reads": 24, "before_revision": -1, "after_revision": final["revision"],
            "measured_client_overlaps": overlaps, "independent_final_sql": True}
