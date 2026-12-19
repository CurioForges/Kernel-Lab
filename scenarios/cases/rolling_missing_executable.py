"""A missing executable rejects an update without replacing the active worker."""
import json
import sys

from oracles.ledger import executions, query
from scenarios.common import require

CASE = {
    "id": "rolling_missing_executable",
    "title": "Failed candidate spawn preserves the live generation",
    "families": ["J02"], "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0", "old")
    spec = json.loads((lab.root / "worker0-old.json").read_text(encoding="utf-8"))
    path = lab.root / "missing-executable.json"
    absent = lab.root / ("missing-lab-worker.exe" if sys.platform == "win32" else "missing-lab-worker")
    assert not absent.exists()
    spec["command"] = str(absent)
    spec["args"][2] = "replacement"
    lab.save(path, spec)

    def instance():
        rc, response = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and response["data"]["count"] == 1, response
        row, = response["data"]["handlers"]
        assert row["status"] == "active", row
        return row["instance_id"]

    seen = []
    def call(label, generation):
        r = require(lab.echo(label), "completed")
        assert r["data"] == {"id": label, "role": "worker0", "generation": generation}
        seen.append((label, generation, r["message_id"]))
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (r["message_id"],)) == [
            ("worker0.echo", "completed")]

    old = instance()
    call("before", "old")
    rc, denied = lab.ctl("update", "worker0", "--spec", str(path))
    assert rc != 0 and denied["error"] == "update_failed", denied
    assert "failed to spawn process for domain 'worker0'" in denied["message"], denied
    assert "(os error 2)" in denied["message"], denied
    assert instance() == old
    call("after-rejection", "old")

    path = lab.root / "corrected-executable.json"
    spec["command"] = sys.executable
    lab.save(path, spec)
    rc, accepted = lab.ctl("update", "worker0", "--spec", str(path))
    assert rc == 0, accepted
    new = instance()
    assert new > old
    call("after-correction", "replacement")
    assert [(r["id"], r["generation"], r["message_id"]) for r in executions(lab.root)] == seen
    return {"failure_reply": denied, "old_instance": old, "new_instance": new}
