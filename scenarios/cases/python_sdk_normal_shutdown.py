"""Public normal-close callback rejects new work; independent target and ledger controls."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "python_sdk_normal_shutdown", "title": "Python SDK send and request reject after normal shutdown",
    "families": ["L05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_shutdown_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/sdk_shutdown_probe.py"
    for role in ("target", "subject"):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        code, reply = lab.ctl("attach", "--spec", str(spec))
        assert code == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".echo", "--json")[1]
                 .get("data", {}).get("count"), role + " handler registered")

    def read(path):
        return wait_for(lambda: path.is_file() and json.loads(path.read_text(encoding="utf-8")), path.name)

    initial = read(lab.root / "before.json")
    assert initial["status"] == "completed" and initial["data"] == {"token": "before"}
    (lab.root / "normal-shutdown").touch(exist_ok=False)
    ended = read(lab.root / "after.json")
    assert ended["attempts"] == [
        {"method": m, "status": "local_backpressure", "data": {"submitted": False, "reason": "sdk closed"}}
        for m in ("send", "request")
    ], ended
    assert not ended["before"]["transport_closed"] and not ended["after"]["transport_closed"], ended
    assert ended["after"]["local_backpressure"] - ended["before"]["local_backpressure"] == 2, ended
    for k in ("pending", "results"):
        assert ended["before"][k] == ended["after"][k] == 0, ended
    wait_for(lambda: lab.ctl("handlers", "--target", "subject.echo", "--json")[1]
             .get("data", {}).get("count") == 0, "subject registration removed after normal exit")
    tail = require(lab.call("target.echo", "EchoShutdown", {"token": "after"}), "completed")
    seen = jsonl(lab.root / "shutdown-target.jsonl")
    assert seen == [{"id": r["message_id"], "token": t} for r, t in ((initial, "before"), (tail, "after"))], seen
    audit = query(lab.db, "SELECT message_id,source_domain,status,data FROM audit WHERE message_type='EchoShutdown'")
    assert {(mid, status, json.loads(data)["token"]) for mid, _, status, data in audit} == {
        (row["id"], "completed", row["token"]) for row in seen
    } and len(audit) == 2, audit
    assert {src for mid, src, _, _ in audit if mid == initial["message_id"]} == {"subject"}
    assert not query(lab.db, "SELECT message_id FROM messages WHERE message_type='EchoShutdown'")
    return {"explicit_local_rejections": ["send", "request"], "target_entries": 2,
            "audited_controls": 2, "transport_fault_not_observed": True, "additional_result_slots": 0}
