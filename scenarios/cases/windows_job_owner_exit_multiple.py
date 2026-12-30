"""Verify all three Windows Job children after an isolated kernel exits."""
from scenarios.cases.windows_job_owner_exit import CASE as BASE, run_job_exit

CASE = {
    **BASE,
    "id": "windows_job_owner_exit_multiple",
    "title": "Windows Job reaps a domain and three children when its kernel exits",
    "sources": [*BASE["sources"], "scenarios/cases/windows_job_owner_exit.py"],
}


def run(lab):
    return run_job_exit(lab, 3)
