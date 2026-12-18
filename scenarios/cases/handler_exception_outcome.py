"""Verify exception outcome and independent handler entry for ordinary calls."""
from oracles.ledger import executions, query
from scenarios.common import require

CASE = {"id": "handler_exception_outcome", "title": "A raised Python handler error is not a successful result",
        "families": ["B06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
        "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                    "scenarios/common.py"]}


def run(lab):
    lab.attach("worker0")
    target = "worker0.echo"
    failed = require(lab.echo("ordinary-exception", "raise"), "execution_failed")
    good = require(lab.echo("ordinary-success"), "completed")
    assert good["data"] == {"id": "ordinary-success", "role": "worker0", "generation": "old"}, good
    assert failed.get("data") != {"id": "ordinary-exception", "role": "worker0", "generation": "old"}, failed
    rows = [("ordinary-exception", "raise", failed["message_id"], "execution_failed"),
            ("ordinary-success", "echo", good["message_id"], "completed")]
    assert len({row[2] for row in rows}) == len(rows)
    entries = executions(lab.root)
    assert [(e["id"], e["mode"], e["message_id"]) for e in entries] == [(i, m, uid) for i, m, uid, _ in rows]
    for _, _, uid, status in rows:
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (uid,)) == [(target, status)]
    return {"entries": entries, "outcomes": [failed, good]}

