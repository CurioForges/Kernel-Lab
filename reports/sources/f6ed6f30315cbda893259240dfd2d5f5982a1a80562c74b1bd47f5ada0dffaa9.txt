import hashlib
from oracles.ledger import executions, query, snapshot, check_load
from scenarios.common import require

CASE = {'id': 'objects', 'title': 'C4 object persistence', 'families': ['G07'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py']}

def run(lab):
    expected = hashlib.sha256(bytes(range(256)) * 32768).hexdigest()
    lab.attach("worker0")
    wanted = {"size": 8388608, "sha256": expected}
    assert require(lab.call("worker0.file", "File", {"write": True}), "completed")["data"] == wanted
    lab.kill("after confirmed object put")
    lab.start()
    lab.attach("worker0", "restarted")
    actual = require(lab.call("worker0.file", "File", {"write": False}), "completed")["data"]
    assert actual == wanted, actual
    return actual
