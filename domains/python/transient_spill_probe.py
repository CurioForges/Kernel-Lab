"""Ordinary SDK source and sink for bounded transient traffic."""
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
policies = ("Volatile", "Ephemeral")


def contract(kinds, example):
    return {"purpose": "Test bounded transient SDK delivery", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": example, "result": {}}}
        for kind in kinds]}


def append(name, row):
    with Path(name).open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


if role != "spillsrc":
    Path(role + ".pid").write_text(str(os.getpid()), encoding="utf-8")

    @domain.handler("sink", contract(policies + ("Durable",), {"label": "example", "body": ""}))
    async def sink(msg):
        digest = hashlib.sha256(msg.data["body"].encode("ascii")).hexdigest()
        append(role + "-seen.jsonl", [msg.data["label"], msg.message_id, msg.message_type, digest])
        return {"digest": digest}
else:
    @domain.handler("run", contract(("Run",), {"kind": "Volatile"}))
    async def run(msg):
        kind = msg.data["kind"]
        assert kind in policies
        target = "sink" + kind.lower() + ".sink"
        sent = []
        for i in range(64):
            label = f"lab-spill-{kind}-{i:02d}"
            mid = await domain.send(target, kind, {}, {"label": label, "body": label + "x" * 65536}, timeout=15)
            sent.append((label, mid))
            append(kind + "-sent.jsonl", [label, mid])
        Path(kind + "-submitted").touch()
        for label, mid in sent:
            row = await domain.wait_result(mid, timeout=20)
            append(kind + "-results.jsonl", [label, row])
        return {"count": len(sent)}


asyncio.run(domain.run_async())
