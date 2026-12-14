import hashlib
from oracles.ledger import executions, query, snapshot, check_load
from scenarios.common import require

CASE = {'id': 'admission', 'title': 'Contract admission and result validation', 'families': ['B05', 'B06', 'C08'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py']}

def run(lab):
    lab.attach("worker0")
    require(lab.call("worker0.echo", "Echo", {"id": 42, "mode": "echo"}), "contract_invalid")
    require(lab.echo("wrong-type", kind="Wrong"), "contract_invalid")
    require(lab.echo("missing", target="absent.echo"), "target_invalid")
    require(lab.echo("bad-result", "bad_result"), "response_contract_invalid")
    require(lab.echo("exception", "raise"), "execution_failed")
    require(lab.echo("good"), "completed")
    actual = sorted(x["id"] for x in executions(lab.root))
    assert actual == ["bad-result", "exception", "good"], actual
    return {"executions": actual, "ledger": snapshot(lab.db)}
