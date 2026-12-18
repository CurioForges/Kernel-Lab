"""Invalid isolated managed port configs cannot disturb a valid TCP service."""
from scenarios.cases.managed_port_identity import CASE as IDENTITY_CASE, run as run_identity

CASE = {
    **IDENTITY_CASE,
    "id": "managed_port_config_rejections",
    "title": "Reject duplicate names, zero ports, invalid addresses and occupied addresses",
    "families": ["A02", "K02"],
    "sources": [*IDENTITY_CASE["sources"], "scenarios/cases/managed_port_identity.py",
                "scenarios/cases/candidate_startup_rejections.py"],
}


def run(lab):
    return run_identity(lab, verify_attach_rejections=True, verify_public_conflict=True)
