"""Observe a slow synchronous Node callback and independent delivery."""
from collections import Counter
from pathlib import Path
import hashlib
import os
import shutil
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA

from oracles.ledger import query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "node_sync_callback_slow", "title": "Synchronous Node log callback across an independent progress gate",
    "families": ["L07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/nodejs/slow_callback_probe.cjs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/cases/sdk_pair_routing.py"],
}


def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert hashlib.sha256(entry.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == FROZEN_NODE_SHA
    node = shutil.which("node")
    assert node
    fixture = Path(__file__).resolve().parents[2] / "domains/nodejs/slow_callback_probe.cjs"

    def attach(role, handler):
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": node, "working_dir": str(lab.root),
                        "args": [str(fixture), str(entry), role], "env": {},
                        "auto_restart": False})
        code, reply = lab.ctl("attach", "--spec", str(path))
        assert code == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")[1]
                 .get("data", {}).get("count"), role + " public handler")

    for role, handler in (("producer", "emit"), ("subject", "state"), ("peer", "state")):
        attach(role, handler)

    def emit(token):
        assert require(lab.call("producer.emit", "Emit", {"token": token}), "completed")["data"] == {"token": token}

    def read(role, command="read"):
        data = require(lab.call(role + ".state", "State", {"command": command}), "completed")["data"]
        assert data["command"] == command
        return data["entries"]

    def await_token(role, token):
        def seen():
            rows = read(role)
            return rows if any(x[:2] == ["second", token] for x in rows) else None
        return wait_for(seen, role + " received " + token)

    before = "normal-before"
    emit(before)
    await_token("subject", before)
    await_token("peer", before)

    entered, release = lab.root / "slow-entered", lab.root / "slow-release"
    try:
        emit("slow")
        wait_for(entered.is_file, "subject synchronous callback entered the gate")
        await_token("peer", "slow")
        emit("while-blocked")
        await_token("peer", "while-blocked")
        assert not release.exists() and not (lab.root / "slow-finished").exists()
        lab.save(lab.root / "gate-evidence.json", {"entered": entered.read_text(), "peer": read("peer"), "finished_before_release": False})
    finally:
        release.touch()
    await_token("subject", "while-blocked")
    read("subject", "cancel")
    emit("canceled")
    await_token("peer", "canceled")
    read("subject", "subscribe")
    emit("resumed")
    await_token("peer", "resumed")
    await_token("subject", "resumed")

    tokens = [before, "slow", "while-blocked", "canceled", "resumed"]
    subject, peer = read("subject"), read("peer")
    expected_peer = [(c, t) for t in tokens for c in ("first", "second")]
    expected_subject = []
    for callback, token in expected_peer:
        if token != "canceled":
            expected_subject.append((callback, token))
        if token == "slow" and callback == "first":
            expected_subject.append(("finished", token))
    assert [tuple(row[:2]) for row in subject] == expected_subject, subject
    assert [tuple(row[:2]) for row in peer] == expected_peer, peer
    peer_payloads = {(c, t): row for c, t, row in peer}
    for callback, token, row in subject:
        assert row == peer_payloads["first", token] == peer_payloads["second", token], (callback, row)

    def log_history():
        rows = query(lab.db, "SELECT message,source_domain FROM hub_logs WHERE message LIKE ?",
                     ("lab-node-slow-callback-%",))
        return rows if len(rows) >= len(tokens) else None

    rows = wait_for(log_history, "independent committed log history")
    assert Counter(rows) == Counter(("lab-node-slow-callback-" + t, "producer") for t in tokens)
    assert (lab.root / "slow-finished").is_file()
    lab.save(lab.root / "callback-evidence.json", {"subject": subject, "peer": peer, "history": rows})
    return {"peer_progress_while_subject_callback_blocked": True, "subject_finished_once": True,
            "subject_delivered": 4, "peer_delivered": 5, "cancel_window_peer_only": 1,
            "independent_history_rows": len(rows)}

