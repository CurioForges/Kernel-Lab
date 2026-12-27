"""Ambiguous ordinary environment configuration is rejected before spawn."""
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "domain_env_case_alias", "title": "Public attach rejects ASCII case aliases of ordinary environment keys",
    "families": ["A03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/env_scope_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    lab.attach("worker0")
    role, key, value = "envcheck", "LAB_ENV_CHECK", "synthetic-value"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/env_scope_probe.py"
    marker = lab.root / "candidate.pid"
    wrapper = lab.root / "env-with-spawn-witness.py"
    wrapper.write_text(
        "import os, runpy, sys\nfrom pathlib import Path\n"
        "Path(sys.argv.pop(1)).write_text(str(os.getpid()), encoding='ascii')\n"
        "runpy.run_path(sys.argv.pop(1), run_name='__main__')\n", encoding="utf-8")
    spec = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(wrapper), str(marker), str(fixture), role, str(lab.root), key],
            "auto_restart": False}

    def domains():
        rc, reply = lab.ctl("list")
        assert rc == 0, reply
        return {x["domain_id"]: x["pid"] for x in reply["data"]["domains"]}

    def routes():
        rc, reply = lab.ctl("handlers", "--target", role + ".inspect", "--json")
        assert rc == 0, reply
        return reply["data"]["count"]

    def attach(label, pair):
        path = lab.root / (label + ".json")
        lab.save(path, {**spec, "env": {"PYTHONPATH": str(lab.sdk), **pair}})
        return lab.ctl("attach", "--spec", str(path))

    initial = domains()
    assert set(initial) == {"worker0"} and has_running_pid(initial["worker0"])
    checkpoints = []
    for label, pair in (("case_alias_collision", {key: value, key.lower(): "second-synthetic-value"}),):
        rc, reply = attach(label, pair)
        assert rc != 0 and reply["error"] == "invalid_spec", reply
        assert "environment keys must not differ only by ASCII case" in reply["message"], reply
        assert not marker.exists() and domains() == initial and routes() == 0
        assert has_running_pid(initial["worker0"])
        receipt = require(lab.echo(label), "completed")
        checkpoints.append({"class": label, "spawn_marker_exists": False,
                            "candidate_routes": 0, "other_call": receipt["message_id"]})

    rc, reply = attach("valid", {key: value})
    assert rc == 0, reply
    lab.names.add(role)
    pid = reply["data"]["pid"]
    wait_for(lambda: routes() == 1, "valid environment control registered")
    assert pid != initial["worker0"] and has_running_pid(pid)
    assert int(marker.read_text(encoding="ascii")) == pid
    receipt = require(lab.call(role + ".inspect", "Inspect", {"tag": "valid"}), "completed")
    assert receipt["data"] == {"name": role, "pid": pid, "tag": "valid", "value": value, "message_id": receipt["message_id"]}
    assert jsonl(lab.root / (role + ".jsonl")) == [receipt["data"]]
    for item in checkpoints + [{"other_call": receipt["message_id"]}]:
        assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (item["other_call"],)) == [("completed",)]
    lab.save(lab.root / "env-checkpoints.json", {"rejections": checkpoints, "valid": receipt["data"]})
    return {"rejected_before_spawn": 1, "valid_child_value": value, "surviving_worker": True}
