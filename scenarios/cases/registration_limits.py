"""Measure valid declarations immediately below, at and above the registration limits."""
import sys
import time
from pathlib import Path

from domains.python.registration_limits_probe import LIMITS
from scenarios.common import require

CASE = {
    "id": "registration_limits", "title": "Registration limits use exact counts and UTF-8 byte boundaries",
    "families": ["B03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/registration_limits_probe.py", "scenarios/common.py"],
}

ERRORS = {
    "handlers": ("handler_contract_limit", "handlers"),
    "types": ("invalid_handler_messages", "messages"),
    "name_bytes": ("invalid_handler_name", "handlers/1/name"),
    "type_bytes": ("invalid_handler_message_type", "message_type"),
    "batch_bytes": ("handler_contract_limit", "handlers"),
}


def catalog(lab):
    rc, result = lab.ctl("handlers", "--domain", "limits", "--view", "directory", "--json")
    if rc != 0:
        raise RuntimeError("directory is unavailable")
    return result["data"]


def attempt(lab, axis, n):
    path = lab.root / "limits-spec.json"
    script = Path(__file__).resolve().parents[2] / "domains/python/registration_limits_probe.py"
    lab.save(path, {"domain_id": "limits", "command": sys.executable, "working_dir": str(lab.root),
                   "args": [str(script), "limits"], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"limits fixture attach failed: {result}")
    lab.names.add("limits")
    try:
        deadline = time.monotonic() + 8
        before = catalog(lab)
        while before["routes"] != ["limits.check"]:
            if time.monotonic() >= deadline:
                raise RuntimeError("baseline route not found")
            time.sleep(0.04)
            before = catalog(lab)
        value = require(lab.call("limits.check", "Check", {"axis": axis, "n": n}), "completed")["data"]
        after = catalog(lab)
        assert value["measured"] == n and value["dimension"] == axis, value
        if n <= LIMITS[axis]:
            assert value["status"] == "completed", value
            accepted = value["receipt"]["registered_routes"]
            assert len(accepted) == (n if axis == "handlers" else 2), accepted
            assert after["routes"] == accepted, (after, accepted)
            if axis in {"types", "type_bytes"}:
                types = next(r["message_types"] for r in after["handlers"] if r["target"] == "limits.boundary")
                if axis == "types":
                    assert len(types) == n, types
                else:
                    assert len(types) == 1 and len(types[0].encode("utf-8")) == n, types
            if axis == "name_bytes":
                name = next(r["handler"] for r in after["handlers"] if r["handler"] != "check")
                assert len(name.encode("utf-8")) == n, name
        else:
            assert value["status"] == "contract_invalid", value
            code, field = ERRORS[axis]
            diagnostic = value["receipt"]
            assert (diagnostic["error"], diagnostic["field"]) == (code, field), value
            assert after == before, "over-limit declaration changed the active routes"
        return {"dimension": axis, "measured": n, "compact_json_bytes": value["compact_json_bytes"],
                "status": value["status"], "active_routes": len(after["routes"])}
    finally:
        rc, result = lab.ctl("detach", "limits")
        if rc:
            raise RuntimeError(f"could not detach limits fixture: {result}")
        lab.names.remove("limits")


def run(lab):
    checks = []
    for axis, limit in LIMITS.items():
        for n in (limit - 1, limit, limit + 1):
            checks.append(attempt(lab, axis, n))
            lab.save(lab.root / "registration-limit-checks.json", checks)
    return {"checks": checks}
