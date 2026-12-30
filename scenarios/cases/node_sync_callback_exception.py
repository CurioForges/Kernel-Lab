"""Compare a raising synchronous Node callback with an independent non-throwing subscriber."""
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
    "id": "node_sync_callback_exception", "title": "Synchronous Node log callback exception isolates the next callback",
    "families": ["L07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/nodejs/sync_callback_probe.cjs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/cases/sdk_pair_routing.py"],
}


def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    assert hashlib.sha256(entry.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == FROZEN_NODE_SHA
    node = shutil.which("node")
    assert node
    fixture = Path(__file__).resolve().parents[2] / "domains/nodejs/sync_callback_probe.cjs"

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

    normal = ["control-before", "raise-one", "control-after"]
    for token in normal:
        emit(token)
        await_token("subject", token)
        await_token("peer", token)
    read("subject", "cancel")
    canceled = ["raise-canceled", "cancel-end"]
    for token in canceled:
        emit(token)
        await_token("peer", token)
    assert {row[1] for row in read("subject")} == set(normal)
    read("subject", "subscribe")
    tail = ["raise-resumed", "final-control"]
    for token in tail:
        emit(token)
        await_token("peer", token)
        await_token("subject", token)

    def expected(tokens, raises):
        for token in tokens:
            yield ("first", token)
            if raises and token.startswith("raise-"):
                yield ("raised", token)
            yield ("second", token)

    subject, peer = read("subject"), read("peer")
    assert [tuple(x[:2]) for x in subject] == list(expected(normal + tail, True)), subject
    assert [tuple(x[:2]) for x in peer] == list(expected(normal + canceled + tail, False)), peer
    matching = {(name, token): row for name, token, row in peer}
    for name, token, row in subject:
        if name != "raised":
            assert row == matching[name, token] == matching["first", token] == matching["second", token], row

    def log_history():
        rows = query(lab.db, "SELECT message,source_domain FROM hub_logs WHERE message LIKE ?",
                     ("lab-node-callback-%",))
        return rows if len(rows) >= 7 else None

    rows = wait_for(log_history, "independent committed log history")
    assert Counter(rows) == Counter(("lab-node-callback-" + t, "producer") for t in normal + canceled + tail)
    lab.save(lab.root / "callback-evidence.json", {"subject":subject,"peer":peer,"history":rows})
    return {"synchronous_callback_failures": 2, "subject_delivered": 5, "peer_delivered": 7,
            "cancel_window_peer_only": 2, "independent_history_rows": len(rows),
            "later_callbacks_and_business_requests_completed": True}
