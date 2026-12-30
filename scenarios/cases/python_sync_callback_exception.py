"""Compare a raising synchronous Python callback with an independent non-throwing subscriber."""
from collections import Counter
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "python_sync_callback_exception", "title": "Synchronous Python log callback exception isolates the next callback",
    "families": ["L07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sync_callback_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sync_callback_probe.py"

    def attach(role, handler):
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), role], "env": {"PYTHONPATH": str(lab.sdk)},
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
                     ("lab-callback-%",))
        return rows if len(rows) >= 7 else None

    rows = wait_for(log_history, "independent committed log history")
    assert Counter(rows) == Counter(("lab-callback-" + t, "producer") for t in normal + canceled + tail)
    return {"synchronous_callback_failures": 2, "subject_delivered": 5, "peer_delivered": 7,
            "cancel_window_peer_only": 2, "independent_history_rows": len(rows),
            "later_callbacks_and_business_requests_completed": True}
