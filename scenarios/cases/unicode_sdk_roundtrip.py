"""Sample C13 valid Unicode through the normal SDK path, not raw framing."""
import json
import sys
from pathlib import Path
from scenarios.common import require
from scenarios.cases.notify_telemetry_semantics import wait_for
from oracles.ledger import query

CASE = {
    "id": "unicode_sdk_roundtrip", "title": "Normal public SDK Unicode business round trip",
    "families": ["C13"], "scope": "partial family sample", "platforms": ["windows", "linux"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/python/unicode_sender.py",
                "scenarios/common.py", "scenarios/cases/notify_telemetry_semantics.py", "oracles/ledger.py"],
}


def run(lab):
    lab.attach("worker0")
    spec = lab.root / "sender.json"
    lab.save(spec, {"domain_id": "sender", "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/python/unicode_sender.py"),
                             str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(spec))[0] == 0
    lab.names.add("sender")
    wait_for(lambda: lab.ctl("handlers", "--target", "sender.send", "--json")[1]
             .get("data", {}).get("count"), "sender registered")
    receipt = require(lab.call("sender.send", "Send", {}), "completed")
    assert receipt["data"] == {"calls": 5}

    def rows(name):
        return [json.loads(line) for line in (lab.root / name).read_text(encoding="utf-8").split("\n") if line]

    replies, seen = rows("unicode-receipts.jsonl"), rows("worker0-executions.jsonl")
    assert len(replies) == len(seen) == 5
    assert [list(map(ord, row["sent"])) for row in replies[1:4]] == [
        [27721, 23383, 45, 233], [128578, 45, 101, 769], [111, 110, 101, 10, 23383, 13, 10, 116, 119, 111],
    ]
    ids = set()
    for item, executed in zip(replies, seen):
        value, reply = item["sent"], item["receipt"]
        mid = reply["message_id"]
        assert mid == executed["message_id"] and mid not in ids
        assert reply["status"] == "completed" and executed["id"] == value
        assert reply["data"] == {"id": value, "role": "worker0", "generation": "old"}
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            ("worker0.echo", "completed")]
        ids.add(mid)
    assert replies[0]["sent"] == "ordinary-ascii" and replies[-1]["sent"] == "ordinary-after"
    return {"ascii_controls": 2, "unicode": 3, "unique_completed": len(ids)}
