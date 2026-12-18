"""Verify log channel segregation when two real emit handlers overlap."""
from collections import Counter
import json

from scenarios.cases.log_mode_isolation import PRODUCERS, PREFIX, run as verify_modes, wait_for
from scenarios.common import require

CASE = {
    "id": "log_mode_overlap", "title": "Gated two-domain log overlap and positive console oracle",
    "families": ["H01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_mode_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_mode_isolation.py", "scenarios/common.py"],
}


def run(lab):
    (lab.root / "require-log-overlap").touch(exist_ok=False)
    receipts = []

    def emit(lab):
        wait_for(lambda: lab.ctl("handlers", "--target", "listener.emitpair", "--json")[1]
                 .get("data", {}).get("count") == 1, "SDK driver route")
        outer = require(lab.call("listener.emitpair", "EmitPair", {}), "completed")
        inner = outer["data"]["receipts"]
        assert len(inner) == len(PRODUCERS)
        for role, reply in zip(PRODUCERS, inner):
            assert reply["status"] == "completed" and reply["data"] == {"producer": role}, reply
            receipts.append(reply["message_id"])
        assert all(receipts) and len(set(receipts)) == 2 and outer["message_id"] not in receipts

    evidence = verify_modes(lab, emit=emit)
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
    return {**evidence, "handler_windows": [start, end], "console_occurrences": dict(observed),
            "producer_receipts": receipts}
