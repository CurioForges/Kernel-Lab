"""Synthetic request source and gated processor; evidence is independent of SQLite."""
import asyncio
import json
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, generation, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)


def record(kind, value):
    with (root / f"{role}-{generation}-{kind}.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(value) + "\n")
        out.flush()
        os.fsync(out.fileno())


def contract(kind, result):
    return {"purpose": kind, "version": 1, "messages": [{"message_type": kind,
        "params_schema": {"const": {}}, "data_schema": {"const": {}},
        "result_schema": {"const": result}, "example": {"params": {}, "data": {}, "result": result}}]}


if role == "source":
    @domain.handler("begin", contract("Begin", {"sent": True}))
    async def begin(_):
        await domain.request("target.finish", "Finish", {}, {}, timeout=30)
        return {"sent": True}
else:
    @domain.handler("finish", contract("Finish", {"effect": "done"}))
    async def finish(msg):
        record("entered", {"message_id": msg.message_id})
        deadline = asyncio.get_running_loop().time() + 25
        while not (root / "release-worker").exists():
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError("controller did not release gate")
            await asyncio.sleep(0.03)
        record("effect", {"message_id": msg.message_id})
        return {"effect": "done"}


asyncio.run(domain.run_async())
