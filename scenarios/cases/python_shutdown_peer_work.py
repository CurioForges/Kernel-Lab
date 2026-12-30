"""Normal public SDK shutdown is not a terminal receipt for submitted peer work."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require

CASE = {
    "id": "python_shutdown_peer_work", "title": "Normal Python SDK shutdown leaves accepted peer work authoritative",
    "families": ["L05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/shutdown_peer_probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py", "scenarios/cases/source_disconnect.py", "scenarios/common.py"],
}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/shutdown_peer_probe.py"
    pids = {}
    for role, method in (("target", "work"), ("source", "submit")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        rc, out = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, out
        lab.names.add(role)
        pids[role] = out["data"]["pid"]
        eventually(lambda: route_count(lab, role + "." + method) == 1, role + " route registered")
    assert all(has_running_pid(pid) for pid in pids.values())
    sent = require(lab.call("source.submit", "Durable", {}), "completed")
    mid = sent["data"]["child_id"]

    def read(name):
        p = lab.root / name
        return eventually(lambda: p.is_file() and json.loads(p.read_bytes()), name)

    def state():
        return query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,))

    def terminals():
        return query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))

    assert read("target-entered.json") == {"message_id": mid, "kind": "gated"}
    eventually(lambda: state() == [("started",)], "peer request Started")
    assert not terminals() and not (lab.root / "effects.jsonl").exists()
    (lab.root / "go-close").touch(exist_ok=False)
    close = read("normal-close.json")
    assert close["gate"] and not close["stats"]["transport_closed"], close
    eventually(lambda: route_count(lab, "source.submit") == 0 and not has_running_pid(pids["source"]),
               "normal source SDK exit observed")
    lab.names.discard("source")
    assert state() == [("started",)] and not terminals()
    assert has_running_pid(pids["target"]) and not (lab.root / "effects.jsonl").exists()
    lab.save(lab.root / "before-release.json", {"pids": pids, "source_exited": True, "child_id": mid,
                                                "active": state(), "terminal": terminals(), "effects": []})
    (lab.root / "go-complete").touch(exist_ok=False)
    rows = eventually(terminals, "peer terminal recorded")
    assert len(rows) == 1 and rows[0][0] == "completed" and json.loads(rows[0][1]) == {"done": True, "kind": "gated"}
    assert not state()
    control = require(lab.call("target.work", "Durable", {"kind": "control"}), "completed")
    assert control["data"] == {"done": True, "kind": "control"}
    assert jsonl(lab.root / "effects.jsonl") == [{"message_id": mid, "kind": "gated"},
                                                 {"message_id": control["message_id"], "kind": "control"}]
    return {"normal_source_exit_before_release": True, "authoritative_child": mid, "terminal": rows,
            "independent_control": control["message_id"]}
