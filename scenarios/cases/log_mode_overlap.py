"""Verify log channel segregation when two real emit handlers overlap."""
from collections import Counter
import json

from scenarios.cases.log_mode_isolation import PRODUCERS, PREFIX, run as verify_modes, wait_for

CASE = {
    "id": "log_mode_overlap", "title": "Gated two-domain log overlap and positive console oracle",
    "families": ["H01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_mode_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_mode_isolation.py", "scenarios/common.py"],
}


def run(lab):
    (lab.root / "require-log-overlap").touch(exist_ok=False)
    evidence = verify_modes(lab)
    start = json.loads((lab.root / "logalpha-log-window.json").read_bytes())
    end = json.loads((lab.root / "logbeta-log-window.json").read_bytes())
    assert max(start[0], end[0]) < min(start[1], end[1]), (start, end)
    expected = Counter({PREFIX + role + "-console": 1 for role in PRODUCERS})

    def console():
        lines = (lab.root / "kernel.log").read_text(encoding="utf-8", errors="replace").splitlines()
        return Counter({tag: sum(tag in line for line in lines) for tag in expected})

    observed = wait_for(lambda: (c if sum((c := console()).values()) >= 2 else None),
                        "both console-only positive controls")
    assert observed == expected, observed
    return {**evidence, "handler_windows": [start, end], "console_occurrences": dict(observed)}
