"""Schema rejection at the public attach entry must not start a candidate."""
import sys
from pathlib import Path

from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "attach_spec_schema_rejection",
    "title": "Public attach rejects invalid configuration without applying it",
    "families": ["A02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    lab.attach("worker0")
    expected = [("unknown_field", "unexpected_lab_field", True, "unknown field"),
                ("wrong_field_type", "auto_restart", "lab-not-a-boolean", "expected a boolean")]

    def route(role):
        rc, reply = lab.ctl("handlers", "--target", role + ".echo", "--json")
        assert rc == 0 and reply["ok"], reply
        return reply["data"]["handlers"]

    def domains():
        rc, reply = lab.ctl("list")
        assert rc == 0 and reply["ok"], reply
        return [(row["domain_id"], row["pid"]) for row in reply["data"]["domains"]]

    initial_domains = domains()
    [(_, worker_pid)] = initial_domains
    [initial_route] = route("worker0")
    assert has_running_pid(worker_pid)
    probe = Path(__file__).resolve().parents[2] / "domains/python/probe.py"
    marker = lab.root / "candidate-started.pid"
    wrapper = lab.root / "mark-and-run.py"
    wrapper.write_text(
        "import os, runpy, sys\nfrom pathlib import Path\n"
        "Path(sys.argv.pop(1)).write_text(str(os.getpid()), encoding='ascii')\n"
        "runpy.run_path(sys.argv.pop(1), run_name='__main__')\n",
        encoding="utf-8")
    spec = {"domain_id": "worker1", "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(wrapper), str(marker), str(probe), "worker1", "control", str(lab.root)],
            "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    receipts, rejected = {}, {}
    for label, field, value, diagnostic in expected:
        assert not marker.exists() and not route("worker1")
        before = require(lab.echo("before-" + label), "completed")
        path = lab.root / (label + ".json")
        lab.save(path, {**spec, field: value})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        assert rc != 0 and reply["error"] == "invalid_spec", reply
        detail = reply["message"]
        assert diagnostic in detail, reply
        if label == "unknown_field":
            assert field in detail, reply
        assert domains() == initial_domains and has_running_pid(worker_pid)
        [retained] = route("worker0")
        assert retained["instance_id"] == initial_route["instance_id"]
        assert not marker.exists() and not route("worker1")
        after = require(lab.echo("after-" + label), "completed")
        receipts.update({x["data"]["id"]: x["message_id"] for x in (before, after)})
        rejected[label] = {"error": reply["error"], "diagnostic": detail,
                           "named_field": field in detail}

    # Same executable/spec (without the invalid option) must actually start and serve.
    path = lab.root / "valid.json"
    lab.save(path, spec)
    rc, reply = lab.ctl("attach", "--spec", str(path))
    assert rc == 0 and reply["ok"], reply
    lab.names.add("worker1")
    candidate_pid = reply["data"]["pid"]
    assert candidate_pid != worker_pid and has_running_pid(candidate_pid)
    assert int(marker.read_text(encoding="ascii")) == candidate_pid
    wait_for(lambda: route("worker1"), "valid control route")
    [row] = route("worker1")
    assert row["instance_id"] != initial_route["instance_id"]
    control = require(lab.echo("valid-control", target="worker1.echo"), "completed")
    assert control["data"]["generation"] == "control"
    receipts["valid-control"] = control["message_id"]
    observed = executions(lab.root)
    assert len(observed) == len(receipts) == len(set(receipts.values())) == 5
    assert {row["id"]: row["message_id"] for row in observed} == receipts
    for label, mid in receipts.items():
        target = "worker1.echo" if label == "valid-control" else "worker0.echo"
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            (target, "completed")]
    return {"rejected": rejected, "retained_owner": True, "invalid_candidate_started": False,
            "valid_candidate_marker_pid_matches": True, "receipts": receipts}
