"""Cross-check progress stream, active snapshots, domain cleanup and durable history."""
import sys
import time
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.common import require

CASE = {
    "id": "progress_state_isolation", "title": "Progress state and domain ownership agree across live and active views",
    "families": ["H06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/progress_state_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}
PREFIX = "lab-progress-"


def wait_for(probe, label):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(.025)
    raise RuntimeError("progress fixture checkpoint timed out: " + label)


def attach(lab, role, route):
    path = lab.root / (role + "-spec.json")
    lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/progress_state_probe.py"),
                             role, str(lab.root)],
                    "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add(role)
    wait_for(lambda: lab.ctl("handlers", "--target", role + "." + route, "--json")[1]
             .get("data", {}).get("count"), role + " ready")


def run(lab):
    attach(lab, "listener", "snapshot")
    wait_for((lab.root / "progress-subscribed").exists, "query listener subscribed")
    for role in ("alpha", "beta"):
        attach(lab, role, "emit")

    def stream():
        try:
            return jsonl(lab.root / "progress-live.jsonl")
        except ValueError:
            return []

    sent = []

    def emit(role, label, expected=None, **fields):
        reply = require(lab.call(role + ".emit", "Emit", {"label": label, **fields}), "completed")
        assert reply["data"] == {"emitted": label}
        if expected is None:
            return
        row = wait_for(lambda: next((r for r in stream() if r["message"] == PREFIX + label), None), label)
        state, done, waiting = expected
        assert (row["source_domain"], row["key"], row["state"], row["done"], row["waiting"], row["frac"]) == (
            role, "shared", state, done, waiting, fields["frac"]), row
        sent.append(label)

    def active_rows():
        reply = require(lab.call("listener.snapshot", "Snapshot", {}), "completed")["data"]
        assert reply["count"] == len(reply["progress"])
        rows = [r for r in reply["progress"] if r["message"].startswith(PREFIX)]
        assert len({(r["source_domain"], r["key"]) for r in rows}) == len(rows)
        return {r["source_domain"]: r for r in rows}

    def active():
        return {role: row["message"].removeprefix(PREFIX) for role, row in active_rows().items()}

    assert active() == {}
    emit("alpha", "alpha-running", ("running", False, True), state="running", done=True, waiting=True, frac=.25)
    emit("beta", "beta-running", ("running", False, False), frac=.375)
    assert active() == {"alpha": "alpha-running", "beta": "beta-running"}
    emit("alpha", "alpha-completed", ("completed", True, False),
         state="completed", done=False, waiting=True, frac=.5)
    assert active() == {"beta": "beta-running"}
    emit("beta", "beta-failed", ("failed", True, False), state="failed", waiting=True, frac=.625)
    assert active() == {}
    emit("alpha", "alpha-cancellable", ("running", False, False), frac=.75)
    emit("beta", "beta-invalid-control", ("running", False, True), frac=.625, waiting=True)
    before_invalid = active_rows()
    assert {role: row["message"] for role, row in before_invalid.items()} == {
        "alpha": PREFIX + "alpha-cancellable", "beta": PREFIX + "beta-invalid-control",
    }
    # The same producer sends the log before its business reply. Query after each
    # reply, before any positive update could overwrite a wrongly accepted record.
    # Conflicting legacy fields would terminate the key if invalid state fell back.
    for label, state in (
        ("alpha-invalid", "invalid"),
        ("alpha-invalid-empty", ""),
        ("alpha-invalid-type", 1),
    ):
        emit("alpha", label, state=state, done=True, waiting=True, frac=.9375)
        assert active_rows() == before_invalid, label
    # Following same-source live event bounds the previously submitted invalid frames.
    emit("alpha", "alpha-cancelled", ("cancelled", True, False), state="cancelled", waiting=True, frac=.875)
    assert active_rows() == {"beta": before_invalid["beta"]}
    emit("alpha", "alpha-reused", ("running", False, False), frac=.125)
    emit("beta", "beta-retained", ("running", False, False), frac=.25)
    assert active() == {"alpha": "alpha-reused", "beta": "beta-retained"}
    assert lab.ctl("detach", "alpha")[0] == 0
    lab.names.remove("alpha")
    wait_for(lambda: active() == {"beta": "beta-retained"}, "detach removes only alpha's progress")
    attach(lab, "alpha", "emit")
    emit("alpha", "alpha-reattached", ("running", False, False), frac=.5)
    assert active() == {"alpha": "alpha-reattached", "beta": "beta-retained"}
    emit("alpha", "alpha-legacy-done", ("completed", True, False), done=True, waiting=True, frac=.625)
    assert active() == {"beta": "beta-retained"}
    assert [r["message"].removeprefix(PREFIX) for r in stream()] == sent
    assert not query(lab.db, "SELECT message FROM hub_logs WHERE message LIKE ?", (PREFIX + "%",))
    return {"verified_live_updates": len(sent), "explicit_states": 4, "legacy_done": True,
            "bad_state_not_delivered": True, "invalid_variants": ["unknown_string", "empty_string", "integer"],
            "invalid_active_rows_unchanged": ["source", "other_domain"], "same_key_distinct_domains": True,
            "detach_cleared_only_owner": True, "persisted_progress_rows": 0}
