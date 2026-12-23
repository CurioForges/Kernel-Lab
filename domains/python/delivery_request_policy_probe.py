"""Ordinary SDK single-request samples using three documented message policies."""
import asyncio
import json
from pathlib import Path
import sys

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
policies = ("Durable", "Volatile", "Ephemeral")

def contract(*kinds):
    return {"purpose": "Ordinary request policy sample", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}
    } for kind in kinds]}

def record(name, row):
    with Path(name + ".jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")

if role == "target":
    @domain.handler("work", contract(*policies))
    async def work(msg):
        result = {"marker": msg.data["marker"], "kind": msg.message_type}
        record("executed", {"message_id": msg.message_id, "result": result})
        return result
else:
    @domain.on_receipt
    def observe(receipt):
        if receipt.get("target") == "target.work":
            record("observed", {key: receipt.get(key) for key in
                                ("message_id", "logical_id", "seq", "target", "status", "data")})

    @domain.handler("drive", contract("Drive"))
    async def drive(msg):
        kind = msg.data["kind"]
        assert kind in policies
        # Use the SDK's public request operation, not send/wait in the fixture.
        receipt = await domain.request("target.work", kind, {}, {"marker": kind + "-request"}, timeout=10)
        record("returned", {"kind": kind, "receipt": receipt})
        return receipt

asyncio.run(domain.run_async())
