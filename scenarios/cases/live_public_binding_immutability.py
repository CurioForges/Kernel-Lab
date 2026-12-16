"""A live domain keeps its TCP entry points when rolling specs change bindings."""
from scenarios.cases.managed_port_rolling import CASE as ROLLING_CASE, run as rolling_run

CASE = {
    **ROLLING_CASE,
    "id": "live_public_binding_immutability",
    "title": "Rolling update rejects adding, removing or moving public bindings",
    "families": ["K02"],
    "sources": [*ROLLING_CASE["sources"], "scenarios/cases/managed_port_rolling.py"],
}


def run(lab):
    return rolling_run(lab, verify_binding_changes=True)
