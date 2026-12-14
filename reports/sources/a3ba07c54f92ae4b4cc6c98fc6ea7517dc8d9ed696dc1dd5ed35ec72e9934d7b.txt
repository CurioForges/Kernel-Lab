import hashlib
from oracles.ledger import executions, query, snapshot, check_load
from scenarios.common import require

CASE = {'id': 'rolling', 'title': 'Rolling update and failed candidate', 'families': ['J03', 'J04'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py']}

def run(lab):
    lab.attach("worker0")
    assert require(lab.echo("old"), "completed")["data"]["generation"] == "old"
    assert lab.attach("worker0", "new", update=True)[0] == 0
    assert require(lab.echo("new"), "completed")["data"]["generation"] == "new"
    assert lab.attach("worker0", "fail", update=True)[0] != 0
    assert require(lab.echo("after-failure"), "completed")["data"]["generation"] == "new"
    assert [(x["id"], x["generation"]) for x in executions(lab.root)] == [("old", "old"), ("new", "new"), ("after-failure", "new")]
    return {"executions": executions(lab.root), "ledger": snapshot(lab.db)}
