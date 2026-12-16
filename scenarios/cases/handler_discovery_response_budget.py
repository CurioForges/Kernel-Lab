"""Exercise the full discovery budget with bounded, valid SDK registrations."""
import json
from pathlib import Path
import sys

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "handler_discovery_response_budget", "title": "Full discovery budget, explicit rejection and narrow recovery",
    "families": ["B10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/discovery_budget_probe.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}

BUDGET = 3 * 1024 * 1024
LENGTH = 523820


def compact_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/discovery_budget_probe.py"

    def get(view, *filters):
        rc, reply = lab.ctl("handlers", "--view", view, "--scope", "business", "--json", *filters)
        assert rc == 0, reply
        return reply["data"]

    def verify(data, targets):
        assert data["count"] == len(targets) and data["routes"] == targets, data["routes"]
        assert [row["target"] for row in data["handlers"]] == targets
        conservative = 0
        for row in data["handlers"]:
            assert len(row["contract"]["messages"]) == 1
            assert row["contract"]["messages"][0]["example"]["data"] == "x" * LENGTH
            conservative += 2 * compact_size(row["contract"]) + 4 * len(row["target"]) + 256
        return conservative

    routes = []
    measured = {}
    for i in range(4):
        name = f"budget{i}"
        target = f"{name}.sample"
        routes.append(target)
        path = lab.root / f"{name}.json"
        lab.save(path, {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), name, str(LENGTH)], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        assert rc == 0, reply
        lab.names.add(name)
        wait_for(lambda: get("directory")["routes"] == routes, f"{target} visible")
        if i < 3:
            data = get("full")
            measured[len(routes)] = verify(data, routes)
            assert compact_size(data) < BUDGET
    assert measured[2] < BUDGET - 512 * 1024, measured
    assert 0 <= BUDGET - measured[3] <= 1024, measured
    narrow = get("full", "--target", routes[-1])
    above = measured[3] + verify(narrow, [routes[-1]])
    assert above > BUDGET, above
    rc, reject = lab.ctl("handlers", "--view", "full", "--scope", "business", "--json")
    assert rc != 0 and reject.get("error") == "handler_discovery_limit", reject
    assert not any(key in (reject.get("data") or {}) for key in ("handlers", "routes", "count")), reject
    assert get("full", "--target", routes[-1]) == narrow
    assert get("directory")["routes"] == routes
    assert require(lab.call(routes[-1], "Probe", "live-check"), "completed")["data"] == {"ok": True}
    return {"conservative_full_budget": BUDGET, "below": measured[2], "near": measured[3], "above": above,
            "explicit_error": reject["error"], "complete_directory_count": 4,
            "narrowed_full_count": 1, "positive_handler_after_rejection": True}
