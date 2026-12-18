"""An ordinary env override stays inside the intended SDK child."""
import os
from pathlib import Path
import sys
import uuid

from oracles.ledger import jsonl, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "domain_env_override_isolation", "title": "Accepted child env stays local to the target domain",
    "families": ["A03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/env_scope_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/env_scope_probe.py"
    key = "LAB_SCOPE_" + uuid.uuid4().hex.upper()
    assert key not in os.environ
    os.environ[key] = "host-synthetic"
    sub = type(lab)(lab.args, lab.root / "scope", lab.sdk)
    sub.env[key] = os.environ[key]
    pids, observed = {}, {}
    try:
        sub.start()

        def attach(name, env):
            spec = {"domain_id": name, "command": sys.executable, "working_dir": str(sub.root),
                    "args": [str(fixture), name, str(sub.root), key],
                    "env": {"PYTHONPATH": str(sub.sdk), **env}, "auto_restart": False}
            path = sub.root / (name + ".json")
            sub.save(path, spec)
            rc, out = sub.ctl("attach", "--spec", str(path))
            assert rc == 0 and out["ok"], out
            sub.names.add(name)
            pids[name] = out["data"]["pid"]
            wait_for(lambda: sub.ctl("handlers", "--target", name+".inspect", "--json")[1]
                     .get("data", {}).get("count") == 1, name + " registration")

        def read(name, tag, value):
            reply = require(sub.call(name + ".inspect", "Inspect", {"tag": tag}), "completed")
            mid = reply["message_id"]
            row = {"name": name, "pid": pids[name], "tag": tag, "value": value, "message_id": mid}
            assert reply["data"] == row
            assert has_running_pid(row["pid"])
            assert [r for r in jsonl(sub.root / (name + ".jsonl")) if r["tag"] == tag] == [row]
            assert query(sub.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
                (name + ".inspect", "completed")]
            observed[tag] = row

        attach("sibling", {})
        read("sibling", "before", "host-synthetic")
        assert os.environ[key] == "host-synthetic"
        attach("intended", {key: "target-synthetic"})
        read("intended", "override", "target-synthetic")
        read("sibling", "after", "host-synthetic")
        # A later independent child still inherits the kernel parent's original scope.
        attach("laterpeer", {})
        read("laterpeer", "later", "host-synthetic")
        assert os.environ[key] == "host-synthetic"
        assert len(set(pids.values())) == 3 and sub.p.pid not in pids.values()
        assert len({row["message_id"] for row in observed.values()}) == 4
        return {"host_before": "host-synthetic", "host_after": os.environ[key],
                "observed": observed, "distinct_child_pids": len(set(pids.values()))}
    finally:
        try:
            sub.close()
        finally:
            del os.environ[key]
