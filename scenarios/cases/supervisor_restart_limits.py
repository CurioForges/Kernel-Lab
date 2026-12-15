"""Check native restart delay and finite retry limit against process lifetimes."""
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl
from scenarios.common import require

CASE = {
    "id": "supervisor_restart_limits", "title": "Crash-loop supervision honors disabled restart, cooldown and retry budget",
    "families": ["J10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/restart_limit_probe.py", "domains/python/probe.py",
                "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0")
    witness = Path(__file__).resolve().parents[2] / "domains/python/restart_limit_probe.py"
    delay_ms = 700

    def attach(name, auto):
        path = lab.root / (name + "-restart.json")
        lab.save(path, {"domain_id": name, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(witness), name], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": auto,
                        "max_restarts": 2, "restart_delay_ms": delay_ms})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        if rc:
            raise RuntimeError(f"fixture {name} could not be attached: {reply}")
        lab.names.add(name)

    attach("noloop", False)
    attach("boundedloop", True)

    def events(name):
        try:
            return jsonl(lab.root / (name + "-lifetimes.jsonl"))
        except ValueError:  # concurrent final line
            return []

    def list_domains():
        rc, reply = lab.ctl("list")
        if rc:
            raise RuntimeError("supervisor list did not reply")
        return {x["domain_id"]: x for x in reply["data"]["domains"]}

    seen = {}
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        now = list_domains()
        if len(events("noloop")) >= 2 and len(events("boundedloop")) >= 6 and all(
            now.get(r, {}).get("pid") is None for r in ("noloop", "boundedloop")
        ):
            seen = now
            break
        time.sleep(.1)
    if not seen:
        raise RuntimeError("failed to observe bounded crash-loop end")
    assert seen["boundedloop"]["restarts"] == 3 and seen["noloop"]["restarts"] == 0, seen
    disabled = events("noloop")
    bounded = events("boundedloop")
    assert [r["phase"] for r in disabled] == ["started", "exit_requested"], disabled
    assert [r["phase"] for r in bounded] == ["started", "exit_requested"] * 3, bounded
    assert len({r["pid"] for r in bounded}) == 3
    assert all(a["pid"] == b["pid"] for a, b in zip(bounded[::2], bounded[1::2], strict=True))
    intervals = [(b["ns"] - a["ns"]) / 1e6 for a, b in zip(bounded[1::2][:-1], bounded[2::2], strict=True)]
    assert all(ms >= delay_ms - 10 for ms in intervals), intervals
    # Stay past two nominal intervals to catch a fourth start that a count snapshot could miss.
    end = time.monotonic() + 2 * delay_ms / 1000
    while time.monotonic() < end:
        require(lab.echo("unrelated-witness"), "completed")
        assert events("boundedloop") == bounded and events("noloop") == disabled
        time.sleep(.16)
    final = list_domains()
    for role in ("noloop", "boundedloop"):
        assert final[role]["pid"] is None and final[role]["status"] != "active", final
    return {"configured_restarts": 2, "allowed_restart_processes": 2,
            "disabled_restart_processes": 0, "minimum_delay_configured_ms": delay_ms,
            "observed_intervals_ms": [round(v, 1) for v in intervals],
            "public_counter_includes_denied_attempt": True}
