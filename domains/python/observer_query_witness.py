"""Separate public SDK subscriber for caller-only query result validation."""
import asyncio
import json
import os
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("querywitness")


def capture(kind, row):
    with Path("query-witness.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"kind": kind, "row": row}) + "\n")


@domain.on_receipt
def receipt(row):
    capture("receipt", row)


@domain.on_observation
def observe(row):
    capture("observation", row)


@domain.handler("check", {"purpose": "Separate subscriber receipt positive control", "version": 1, "messages": [{
    "message_type": "Check", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def check(_msg):
    reply = await domain.request("worker0.echo", "Echo", {}, {"id": "query-witness-control", "mode": "echo"})
    return {"id": reply["message_id"], "data": reply["data"], "pid": os.getpid()}


async def start():
    await domain.subscribe_observer()
    Path("query-witness-subscribed").touch(exist_ok=False)


asyncio.run(domain.run_async(on_start=start))
