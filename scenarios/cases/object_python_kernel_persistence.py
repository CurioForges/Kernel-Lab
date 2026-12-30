"""Restart the isolated kernel after a committed C4 write and domain detach."""
from scenarios.cases.object_python_domain_persistence import CASE as DOMAIN_CASE, measure
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    **DOMAIN_CASE,
    "id": "object_python_kernel_persistence",
    "title": "C4 objects survive replacement of a stopped-domain kernel process",
    "sources": [*DOMAIN_CASE["sources"], "scenarios/cases/object_python_domain_persistence.py",
                "scenarios/terminal_delete_fixture.py", "scenarios/recovery_fixture.py",
                "oracles/recovery.py", "oracles/transaction_fault.py"],
}


def run(lab):
    return measure(lab, restart_kernel=abort_owned_kernel)
