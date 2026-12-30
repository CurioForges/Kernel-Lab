"""Isolated Python peer for ordinary cross-language message routing."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": "Route one laboratory message", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]}


@domain.handler("work", contract("Work"))
async def work(msg):
    row = {"receiver": role, "id": msg.message_id, "input": msg.data, "observed_source": msg.source_domain}
    for suffix in ("entries", "effects"):
        with (root / f"{role}-{suffix}.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")
    return {"echo": msg.data, "observed_source": msg.source_domain}


@domain.handler("drive", contract("Drive"))
async def drive(msg):
    mid = await domain.send(msg.data["target"], "Work", {}, msg.data["input"], timeout=6)
    reply = await domain.wait_result(mid, timeout=6)
    return {"sent_id": mid, "result": reply}


asyncio.run(domain.run_async())
