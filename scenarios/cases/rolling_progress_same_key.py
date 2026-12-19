"""Observe two generations of one domain publishing the same active progress key."""
from scenarios.cases.rolling_progress_cleanup import run as rolling_progress

CASE = {
    "id": "rolling_progress_same_key", "title": "Same progress key across two rolling generations",
    "families": ["H06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_progress_probe.py",
                "domains/python/progress_state_probe.py", "scenarios/cases/progress_state_isolation.py",
                "scenarios/cases/rolling_progress_cleanup.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    return rolling_progress(lab, same_key=True)
