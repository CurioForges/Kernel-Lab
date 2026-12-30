"""Offline built-in discovery versus the running control-pipe directory."""
import json
import subprocess
import sys

from oracles.ledger import jsonl, query
from scenarios.common import require
from scenarios.message_contract_fixture import attach

CASE = {
    "id": "offline_builtin_discovery",
    "title": "Offline CLI discovery works without a host or token and exposes only built-ins",
    "families": ["B09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/message_contract_probe.py",
                "scenarios/message_contract_fixture.py", "scenarios/common.py", "oracles/ledger.py"],
}

TYPES = ["StorageInsert", "StorageQuery", "StorageUpdate", "StorageDelete",
         "StorageObjectPut", "StorageObjectGet", "StorageObjectDelete", "StorageObjectList"]


def run(lab):
    def offline(view, target):
        env = {k: v for k, v in lab.env.items() if not k.startswith("ATELIER_")}
        proc = subprocess.run([str(lab.args.kernel), "handlers", "--builtin", "--view", view,
                               "--target", target, "--json"], cwd=lab.root, env=env,
                              capture_output=True, encoding="utf-8", timeout=10,
                              creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        assert proc.returncode == 0, proc.stderr
        response = json.loads(proc.stdout)
        assert response["ok"] and response["id"] is None
        return response["data"]

    def ctl(view, scope, target):
        rc, reply = lab.ctl("handlers", "--view", view, "--scope", scope, "--target", target, "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]

    def offline_views():
        return {v: offline(v, "kernel.storage") for v in ("directory", "full")}

    attach(lab, "provider", "incoming")
    active_pid = lab.p.pid
    business = ctl("full", "business", "provider.incoming")
    assert business["count"] == 1 and business["routes"] == ["provider.incoming"]
    live = offline_views()
    empty = offline("full", "provider.incoming")
    assert empty == {"count": 0, "description": None, "handlers": [], "routes": []}
    for view, data in live.items():
        assert data["count"] == 1 and data["routes"] == ["kernel.storage"]
        row, = data["handlers"]
        assert (row["domain"], row["handler"], row["kind"], row["target"]) == (
            "kernel", "storage", "builtin", "kernel.storage")
        assert "instance_id" not in row and "status" not in row
        if view == "directory":
            assert "contract" not in row and row["message_types"] == TYPES
        else:
            c = row["contract"]
            assert c["purpose"] and c["version"] == 1
            assert [m["message_type"] for m in c["messages"]] == TYPES
            assert all({"params_schema", "data_schema", "result_schema", "example"} <= m.keys() for m in c["messages"])
        assert ctl(view, "builtin", "kernel.storage") == data
    assert not jsonl(lab.root / "entered.jsonl")
    result = require(lab.call("provider.incoming", "Primitive", 7), "completed")
    assert jsonl(lab.root / "entered.jsonl") == [{"id": result["message_id"], "type": "Primitive", "value": 7}]
    assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (result["message_id"],)) == [("completed",)]
    host = lab.p
    lab.close()
    assert host.poll() is not None
    stopped = offline_views()
    assert stopped == live and offline("full", "provider.incoming") == empty
    lab.save(lab.root / "offline-discovery.json", {"host_pid": active_pid, "host_exit": host.returncode,
        "running": live, "stopped": stopped, "offline_business_target": empty})
    return {"offline_host_required": False, "builtin_views": list(live),
            "business_executions": 1, "raw_protocol_tested": False}

