"""Witness all three resolved delivery policies in flight across three targets."""
import json
from pathlib import Path
import subprocess
import sys

from oracles.ledger import jsonl, snapshot
from scenarios.cases.source_disconnect import eventually, route_count
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "mixed_policy_multi_target_intake", "title": "Concurrent intake through all three delivery policies",
    "families": ["M05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/mixed_intake_probe.py", "oracles/ledger.py",
                "scenarios/cases/source_disconnect.py", "scenarios/common.py", "scenarios/recovery_fixture.py"],
}
TARGETS = ("mixone", "mixtwo", "mixthree")
POLICIES = ("Durable", "Volatile", "Ephemeral")


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/mixed_intake_probe.py"
    for role, method in [*((t, "work") for t in TARGETS), ("mixsender", "batch")]:
        p = lab.root / (role + ".json")
        lab.save(p, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                     "args": [str(script), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                     "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(p))[0] == 0
        lab.names.add(role)
        eventually(lambda: route_count(lab, role + "." + method) == 1, role + " ready")

    def records(name):
        try:
            return jsonl(lab.root / (name + ".jsonl"))
        except ValueError:
            return []

    def gathered(kind):
        return [r for t in TARGETS for r in records(t + "-" + kind)]

    opt = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    args = lab.call_args("mixsender.batch", "Mixed", {})
    p = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, **opt)
    try:
        sent = eventually(lambda: x if len(x := records("mixed-sent")) >= 9 else None, "nine admissions")
        entered = eventually(lambda: x if len(x := gathered("entered")) >= 9 else None, "nine entered")
        traces = eventually(lambda: x if len(x := records("mixed-stages")) >= 27 else None, "nine Started")
        assert len(sent) == len(entered) == 9 and len({r[0] for r in entered}) == 9
        assert sorted(r[:4] for r in entered) == sorted(sent)
        assert sorted(r[1:] for r in sent) == sorted(
            [t + ".work", k, t + "-" + k] for t in TARGETS for k in POLICIES)
        for mid, target, kind, _, source, delivery in entered:
            stages = [r[2] for r in traces if r[0] == mid and r[1] == target]
            assert stages == ["sent", "received", "started"]
            assert source == "mixsender" and delivery == kind.lower()
            db = state(lab.db, mid)
            assert not db["audit"]
            if delivery == "durable":
                assert [r[0] for r in db["live"]] == ["started"] and len(db["outbox"]) == 1
            else:
                assert db["live"] == db["outbox"] == []
        assert not gathered("effect") and p.poll() is None
        (lab.root / "mixed-release").touch(exist_ok=False)
        out, _ = p.communicate(timeout=15)
        result = require((p.returncode, json.loads(out)), "completed")["data"]["results"]
        assert sorted(result) == sorted([r[0], "completed", r[3]] for r in entered)
        assert entered == gathered("entered")
        assert sorted(entered) == sorted(gathered("effect"))
        traces = records("mixed-stages")
        for mid, t, _, label, _, policy in entered:
            phases = [r for r in traces if r[0] == mid]
            assert [r[2] for r in phases] == ["sent", "received", "started", "completed"]
            assert all(r[1] == t and r[3:] == phases[0][3:] and None not in r[3:] for r in phases)
            row = state(lab.db, mid)
            assert row["live"] == row["outbox"] == []
            assert [(k, json.loads(data)) for k, data in row["audit"]] == (
                [("completed", {"label": label})] if policy == "durable" else [])
    finally:
        if p.poll() is None:
            p.kill()
            p.communicate(timeout=5)
    final = snapshot(lab.db)
    assert final["integrity"] == [("ok",)] and final["live"] == final["outbox"] == 0
    assert not final["duplicate_terminal"]
    lab.save(lab.root / "resolved-mixed-policy.json", entered)
    return {"simultaneously_started": 9, "target_domains": 3, "policy_counts": dict.fromkeys(
            (s.lower() for s in POLICIES), 3), "unique_effects": 9, "durable_audits": 3, "outbox_after": 0}
