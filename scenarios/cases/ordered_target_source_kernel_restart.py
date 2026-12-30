"""Verify the reversed native domain disconnect order before an isolated restart."""
from scenarios.cases.ordered_source_target_kernel_restart import CASE as SOURCE_FIRST, run_order

CASE = {
    "id": "ordered_target_source_kernel_restart",
    "title": "Target disconnect precedes source disconnect and kernel restart without replay",
    "families": ["M05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": [*SOURCE_FIRST["sources"], "scenarios/cases/ordered_source_target_kernel_restart.py"],
}


def run(lab):
    return run_order(lab, ("target", "source"))
