"""Same-name SDK clients begin normally before and after a controlled Kernel replacement."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "sdk_restarted_kernel_sequence",
    "title": "Fresh SDK sequence on the same database after controlled Kernel replacement",
    "families": ["C06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_pair_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    source, target = "restartsource", "restarttarget"
    route = target + ".work"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_pair_probe.py"
    sql = ("SELECT message_id,logical_id,seq,source_domain,target,policy,status,data "
           "FROM audit WHERE message_type='Work' ORDER BY message_id")

    def attach(role, handler):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "args": [
            str(fixture), role, str(lab.root)], "working_dir": str(lab.root),
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, result = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, result
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")

    expected, records = [], []
    old = lab.p
    for epoch in ("original", "restarted"):
        if epoch == "restarted":
            lab.close()
            assert old.poll() is not None
            lab.start()
            assert old.pid != lab.p.pid and query(lab.db, sql) == records
        attach(target, "work")
        attach(source, "drive")
        payload = {"marker": epoch}
        outer = require(lab.call(source + ".drive", "Drive", {"target": route, "input": payload}),
                        "completed")["data"]
        mid, result = outer["sent_id"], outer["result"]
        assert (result["message_id"], result["status"], result["data"]) == (
            mid, "completed", {"echo": payload})
        rows = query(lab.db, sql)
        row, = [row for row in rows if row[0] == mid]
        assert len(rows) == len(records) + 1 and all(r in rows for r in records)
        assert row[1] and type(row[2]) is int
        assert row[3:7] == (source, route, "durable", "completed") and json.loads(row[7]) == result["data"]
        records.append(row)
        expected.append({"receiver": target, "id": mid, "input": payload})
        for suffix in ("entries", "effects"):
            assert jsonl(lab.root / f"{target}-{suffix}.jsonl") == expected
    assert records[0][2] == records[1][2]
    assert all(records[0][column] != records[1][column] for column in (0, 1))
    for mid, *_ in records:
        pending = state(lab.db, mid)
        assert not pending["live"] and not pending["outbox"], pending
    return {"kernel_pids": [old.pid, lab.p.pid],
            "samples": [{"message_id": r[0], "logical_id": r[1], "seq": r[2]} for r in records]}
