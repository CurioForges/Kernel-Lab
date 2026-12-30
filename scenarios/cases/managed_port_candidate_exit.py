"""A replacement that exits before Ready must leave both old TCP targets intact."""
from scenarios.cases import managed_port_rolling

CASE = {
    "id": "managed_port_candidate_exit", "title": "Candidate exit leaves both managed TCP ports on the old backend",
    "families": ["K04"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": [*managed_port_rolling.CASE["sources"], "scenarios/cases/managed_port_rolling.py"],
}


def run(lab):
    return managed_port_rolling.run(lab, exit_before_ready=True)
