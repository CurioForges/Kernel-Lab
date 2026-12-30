"""Attach the business-provider fixture through the public control plane."""
import sys
import time
from pathlib import Path

OWNER = "contractlab"
ROUTES = [f"{OWNER}.{name}" for name in ("aux", "primary", "reject_batches")]


def handlers(lab):
    rc, result = lab.ctl("handlers", "--domain", OWNER, "--view", "full", "--json")
    if rc:
        raise RuntimeError("handler catalog probe failed")
    return result["data"]


def attach(lab):
    script = Path(__file__).resolve().parents[1] / "domains/python/registration_probe.py"
    spec = {"domain_id": OWNER, "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(script), OWNER], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
    path = lab.root / "contract-fixture.json"
    lab.save(path, spec)
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"contract fixture attach failed: {reply}")
    lab.names.add(OWNER)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        result = handlers(lab)
        if result["count"]:
            assert result["routes"] == ROUTES, result
            return result
        time.sleep(0.04)
    raise RuntimeError("valid SDK fixture did not register")
