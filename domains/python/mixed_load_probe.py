"""Bounded SDK traffic, with separate sender and receiver journals."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)
policies = ("Durable", "Volatile", "Ephemeral")


def contract(kinds, sample):
    return {"purpose": "Bounded mixed delivery qualification", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": sample, "result": {}}}
        for kind in kinds]}


def record(path, row):
    with (root / path).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row) + "\n")


if role == "mixworker":
    @domain.handler("echo", contract(policies, {"label": "example"}))
    async def echo(msg):
        record("mix-worker.jsonl", [msg.data["label"], msg.message_id, msg.message_type])
        return msg.data
else:
    @domain.handler("batch", contract(("RunMixed",), {"phase": "example", "count": 3}))
    async def batch(msg):
        phase, count = msg.data["phase"], msg.data["count"]

        async def one(i):
            kind = policies[i % len(policies)]
            label = f"{phase}-{i}"
            mid = await domain.send("mixworker.echo", kind, {}, {"label": label}, timeout=20)
            record("mix-sent.jsonl", [label, mid, kind])
            result = await domain.wait_result(mid, timeout=20)
            record("mix-results.jsonl", [label, result])

        for start in range(0, count, 8):
            await asyncio.gather(*(one(i) for i in range(start, min(start + 8, count))))
        return {"count": count}


asyncio.run(domain.run_async())
