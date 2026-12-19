"""A zero-bootstrap host updates a dynamic domain from its saved spec, not the attach input file."""
import json

from oracles.ledger import executions, query
from scenarios.common import require

CASE = {
    "id": "dynamic_update_spec_sources", "title": "Zero-bootstrap dynamic updates use retained or explicit specs",
    "families": ["J06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    assert not (lab.root / "assembly.json").exists()

    def instance():
        rc, response = lab.ctl("handlers", "--target", "worker0.echo", "--json")
        assert rc == 0 and response["data"]["count"] == 1, response
        handler = response["data"]["handlers"][0]
        assert handler["status"] == "active", handler
        return handler["instance_id"]

    mids = []

    def check(label, generation):
        value = require(lab.echo(label), "completed")
        assert value["data"] == {"id": label, "role": "worker0", "generation": generation}
        mid = value["message_id"]
        assert query(lab.db, "SELECT status FROM audit WHERE message_id=?", (mid,)) == [("completed",)]
        mids.append((label, mid, generation))

    lab.attach("worker0", "old")
    original = instance()
    check("initial", "old")
    # The original attach JSON is input to the CLI, not a live config source.
    attach_input = lab.root / "worker0-old.json"
    payload = json.loads(attach_input.read_text(encoding="utf-8"))
    payload["args"][2] = "unexpected-file-reload"
    lab.save(attach_input, payload)
    rc, reply = lab.ctl("update", "worker0")
    assert rc == 0, reply
    cached = instance()
    assert cached > original
    check("cached", "old")

    assert lab.attach("worker0", "new", update=True)[0] == 0
    explicit = instance()
    assert explicit > cached
    check("explicit", "new")
    # A well-formed explicit file reaches the supervisor. The retained
    # spec is healthy, but must not be used to start another generation.
    bad = json.loads((lab.root / "worker0-new.json").read_text(encoding="utf-8"))
    bad["args"][2] = "must-not-run"
    absent = lab.root / "missing-explicit-working-dir"
    assert not absent.exists()
    bad["working_dir"] = str(absent)
    invalid = lab.root / "invalid-explicit-spec.json"
    lab.save(invalid, bad)
    rc, reply = lab.ctl("update", "worker0", "--spec", str(invalid))
    assert rc != 0 and "working_dir" in json.dumps(reply), reply
    assert instance() == explicit
    check("invalid-explicit-no-fallback", "new")

    (lab.root / "worker0-new.json").rename(lab.root / "former-explicit-input.json")
    rc, reply = lab.ctl("update", "worker0")
    assert rc == 0, reply
    retained = instance()
    assert retained > explicit
    check("retained-explicit", "new")

    missing = lab.root / "nonexistent-explicit-spec.json"
    rc, reply = lab.ctl("update", "worker0", "--spec", str(missing))
    assert rc != 0, reply
    assert instance() == retained
    check("failed-spec-unchanged", "new")
    assert [(r["id"], r["message_id"], r["generation"]) for r in executions(lab.root)] == mids
    return {"retained_instances": [original, cached, explicit, retained],
            "ignored_mutated_attach_input": True, "continued_after_explicit_file_move": True,
            "bad_explicit_spec_left_current_generation": True}
