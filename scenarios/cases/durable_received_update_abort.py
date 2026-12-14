"""Abort the durable received stage before its SQLite UPDATE can commit."""
from scenarios.stage_update_fixture import run_stage_abort

CASE = {
    "id": "durable_received_update_abort",
    "title": "Durable received UPDATE abort and restart recovery",
    "families": ["D04"],
    "scope": "partial family sample",
    "platforms": ["linux"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py",
                "scenarios/stage_update_fixture.py", "scenarios/recovery_fixture.py", "oracles/ledger.py"],
}


def run(lab):
    return run_stage_abort(lab, "received")
