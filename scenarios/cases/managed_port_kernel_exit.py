"""Prove two public ports become independently reusable after an owned kernel exits."""
from scenarios.cases import managed_port_lifecycle
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "managed_port_kernel_exit", "title": "Managed TCP ports are reusable after abrupt kernel exit",
    "families": ["K06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": [*managed_port_lifecycle.CASE["sources"], "scenarios/cases/managed_port_lifecycle.py",
                "scenarios/terminal_delete_fixture.py"],
}


def run(lab):
    return managed_port_lifecycle.run(lab, force_kernel_exit=abort_owned_kernel)
