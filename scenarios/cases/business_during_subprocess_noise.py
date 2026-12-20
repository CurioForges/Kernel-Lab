"""Separate ordinary subprocess diagnostics from business routing under overlap."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time

from oracles.ledger import executions, query
from scenarios.cases.log_mode_isolation import wait_for
from scenarios.common import require

PREFIX = "lab-noisy-business-"
CASE = {
    "id": "business_during_subprocess_noise",
    "title": "Business calls retain exact results during subprocess diagnostics",
    "families": ["A06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/noisy_business_probe.py",
                "oracles/ledger.py", "scenarios/cases/log_mode_isolation.py", "scenarios/common.py"],
}


def run(lab):
    lab.attach("worker0")
    fixture = Path(__file__).resolve().parents[2] / "domains/python/noisy_business_probe.py"
    spec = lab.root / "noisylogger.json"
    lab.save(spec, {"domain_id": "noisylogger", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(fixture), str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                    "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("noisylogger")
    wait_for(lambda: lab.ctl("handlers", "--target", "noisylogger.emit", "--json")[1]
             .get("data", {}).get("count") == 1, "noise fixture registered")

    windows = []

    def business(phase):
        outcomes = []
        for number in range(5):
            ident = f"case-{number}"
            start = time.time_ns()
            rep = require(lab.echo(ident), "completed")
            end = time.time_ns()
            assert rep["data"] == {"id": ident, "role": "worker0", "generation": "old"}
            outcomes.append(rep["data"])
            windows.append({"phase": phase, "id": ident, "message_id": rep["message_id"],
                            "begin_ns": start, "end_ns": end})
        return outcomes

    quiet = business("quiet")
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: require(lab.call("noisylogger.emit", "Emit", {}), "completed"))
        try:
            wait_for((lab.root / "noise-started").exists, "first diagnostic pair flushed")
            noisy = business("noisy")
        finally:
            (lab.root / "noise-release").touch()
        emission = future.result(timeout=25)
    recovered = business("recovered")
    assert quiet == noisy == recovered
    lab.save(lab.root / "business-windows.json", windows)
    pairs = emission["data"]["pairs"]

    def records():
        return query(lab.db, "SELECT source_domain,layer,level,message FROM hub_logs WHERE message LIKE ?",
                     ("%" + PREFIX + "%",))

    wait_for(lambda: len(records()) >= pairs * 2, "diagnostics persisted")
    logs = {}
    for role, layer, level, message in records():
        row = json.loads(message)
        assert role == "noisylogger" and layer == "SUBPROCESS"
        name = {"INFO": "out", "WARNING": "err"}[level]
        assert row["marker"] == PREFIX + name
        key = (name, row["sequence"])
        assert key not in logs and 0 <= row["sequence"] < pairs
        logs[key] = row["at_ns"]
    assert len(logs) == pairs * 2
    stamps = [logs["out", i] for i in range(pairs)]
    assert stamps == sorted(stamps) and stamps == [logs["err", i] for i in range(pairs)]
    assert stamps[0] < windows[5]["begin_ns"] <= windows[9]["end_ns"] < stamps[-1]
    observed = sum(any(w["begin_ns"] < stamp < w["end_ns"] for stamp in stamps)
                   for w in windows if w["phase"] == "noisy")
    assert observed > 0, "no verified emission inside any real call interval"

    seen = executions(lab.root)
    assert [(x["id"], x["message_id"], x["mode"], x["role"], x["generation"]) for x in seen] == [
        (w["id"], w["message_id"], "echo", "worker0", "old") for w in windows]
    expected = [(w["message_id"], "worker0.echo", "completed") for w in windows] + [
        (emission["message_id"], "noisylogger.emit", "completed")]
    actual = query(lab.db, "SELECT message_id,target,status FROM audit WHERE target IN (?,?)",
                   ("worker0.echo", "noisylogger.emit"))
    assert sorted(actual) == sorted(expected) and len({x[0] for x in actual}) == 16
    assert query(lab.db, "SELECT count(*) FROM audit WHERE data LIKE ?", ("%" + PREFIX + "%",)) == [(0,)]
    return {"quiet_calls": 5, "noisy_calls": 5, "recovered_calls": 5,
            "diagnostic_pairs": pairs, "calls_with_measured_overlap": observed}
