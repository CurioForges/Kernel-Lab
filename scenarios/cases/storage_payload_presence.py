"""Bind public payload round trips and independent raw SQLite JSON to the same records."""
import json
import sys
import time
from pathlib import Path

from oracles.ledger import query, snapshot

FIXTURE = "domains/python/storage_payload_probe.py"
CASE = {
    "id": "storage_payload_presence",
    "title": "Distinguish explicit JSON null, SDK omission, and object data",
    "families": ["F01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", FIXTURE, "oracles/ledger.py"],
}


def run(lab):
    role = "payloadmodel"
    spec = lab.root / "payloadmodel.json"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / FIXTURE)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"payload fixture attach failed: {reply}")
    lab.names.add(role)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        rc, reply = lab.ctl("handlers", "--target", role + ".compare", "--json")
        if not rc and reply.get("data", {}).get("count") == 1:
            break
        time.sleep(.05)
    else:
        raise RuntimeError("payload fixture did not register")

    rc, reply = lab.call(role + ".compare", "ComparePayloads", {})
    assert rc == 0 and reply["status"] == "completed", reply
    writes, reads = reply["data"]["writes"], reply["data"]["reads"]
    expected = {"explicit-null": None, "omitted": {}, "object": {"nested": {"present": None}, "n": 7}}
    assert set(writes) == set(expected) and set(reads) == set(expected) | {"absent-record"}
    physical = {r[0]: r[1:] for r in query(
        lab.db, "SELECT record_id,message_id,category,data FROM store_payloadmodel")}
    assert set(physical) == set(expected)
    for key, value in expected.items():
        w, r = writes[key], reads[key]
        assert w["status"] == r["status"] == "completed" and w["data"]["inserted"]
        items = r["data"]["items"]
        assert len(items) == 1 and items[0]["record_id"] == key and items[0]["data"] == value
        assert physical[key][:2] == (w["message_id"], "payload-proof")
        assert json.loads(physical[key][2]) == value
    assert physical["explicit-null"][2] == "null" and physical["omitted"][2] == "{}"
    assert reads["absent-record"]["status"] == "completed" and reads["absent-record"]["data"]["items"] == []
    ids = [r["message_id"] for r in [*writes.values(), *reads.values()]]
    assert all(ids) and len(set(ids)) == 7
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"round_trips": expected, "null_json": physical["explicit-null"][2],
            "omitted_arg_json": physical["omitted"][2], "missing_record_matches": 0,
            "unique_storage_request_ids": len(ids), "transport_missing_data_field_tested": False}
