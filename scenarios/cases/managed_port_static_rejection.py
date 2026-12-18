"""Ordinary static boot refuses an invalid isolated configuration before launching its domain."""
from scenarios.cases.managed_port_identity import CASE as IDENTITY_CASE, run as run_identity

CASE = {
    **IDENTITY_CASE,
    "id": "managed_port_static_rejection",
    "title": "Static boot rejects duplicate managed bindings without disturbing a separate healthy host",
    "families": ["A02"],
    "sources": [*IDENTITY_CASE["sources"], "scenarios/cases/managed_port_identity.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    return run_identity(lab, verify_static_rejection=True)
