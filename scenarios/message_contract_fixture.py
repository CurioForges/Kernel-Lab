"""Install synthetic contract fixtures without modifying the tested Kernel or SDK."""
import sys
import time
from pathlib import Path


def attach(lab, role, handler):
    script = Path(__file__).resolve().parents[1] / "domains/python/message_contract_probe.py"
    path = lab.root / f"{role}-contract.json"
    lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                   "args": [str(script), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                   "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add(role)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        rc, result = lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")
        if rc == 0 and result["data"]["count"] == 1:
            return
        time.sleep(0.04)
    raise RuntimeError(f"fixture not registered: {role}.{handler}")
