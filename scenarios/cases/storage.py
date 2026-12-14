import hashlib
from oracles.ledger import executions, query, snapshot, check_load
from scenarios.common import require

CASE = {'id': 'storage', 'title': 'Confirmed storage after kernel crash', 'families': ['F01'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py']}

def run(lab):
    lab.attach("worker0")
    expected = {"store-" + str(i) for i in range(20)}
    for ident in sorted(expected):
        require(lab.echo(ident, "store"), "completed")
    lab.kill("after confirmed storage writes")
    lab.start()
    lab.attach("worker0", "restarted")
    r = require(lab.call("worker0.read", "Read", {}), "completed")
    actual = {x["record_id"] for x in r["data"]["items"]}
    stored = {x[0] for x in query(lab.db, "SELECT record_id FROM store_worker0 WHERE category='proof'")}
    assert actual == stored == expected, (actual, stored)
    return {"confirmed": len(expected), "recovered": len(stored), "ledger": snapshot(lab.db)}
