import hashlib
from oracles.ledger import executions, query, snapshot, check_load
from scenarios.common import require

CASE = {'id': 'load', 'title': 'Durable message batch / independent audit', 'families': ['C01'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py']}

def run(lab):
    for name in ("worker0", "worker1", "driver"):
        lab.attach(name)
    require(lab.call("driver.batch", "Batch", {"n": lab.args.messages, "concurrency": lab.args.concurrency}), "completed")
    return check_load(lab.root, lab.db, lab.args.messages)
