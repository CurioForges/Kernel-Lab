"""Abort the live message DELETE during the live terminal transaction."""
from scenarios.terminal_delete_fixture import run_delete_abort

CASE = {
    "id": "terminal_messages_delete_abort",
    "title": "Rollback live terminal commit when its live message DELETE aborts",
    "families": ["D06"],
    "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py",
                "scenarios/terminal_delete_fixture.py", "scenarios/recovery_fixture.py",
                "oracles/ledger.py", "oracles/recovery.py", "oracles/transaction_fault.py"],
}


def run(lab):
    return run_delete_abort(lab, "messages")
