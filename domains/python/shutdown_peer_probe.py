"""Initiate real Python SDK shutdown after a peer accepts a durable call."""
import asyncio
import json
from pathlib import Path
import sys

from atelier_sdk import AtelierDomain

role = sys.argv[1]
sdk = AtelierDomain(role)
empty = {"const": {}}
schema = {"type": "object"}
gate_task = None

def handler(name, label):
    return sdk.handler(name, {"purpose": label, "version": 1, "messages": [{
        "message_type": "Durable", "params_schema": empty, "data_schema": schema,
        "result_schema": schema, "example": {"params": {}, "data": {}, "result": {}},
    }]})

def save(name, data):
    p = Path(name)
    temp = p.with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(p)

async def gate(name):
    for _ in range(1500):
        if Path(name).is_file():
            return
        await asyncio.sleep(.02)
    raise TimeoutError(name)

if role == "source":
    @handler("submit", "Start one gated request")
    async def submit(_):
        mid = await sdk.send("target.work", "Durable", data={"kind": "gated"})
        return {"child_id": mid}

    async def await_shutdown():
        await gate("go-close")
        sdk.shutdown()

    async def start():
        global gate_task
        gate_task = asyncio.create_task(await_shutdown())

    async def close():
        save("normal-close.json", {"gate": Path("go-close").exists(), "stats": sdk.stats()})

else:
    @handler("work", "Peer work with an explicit completion gate")
    async def work(msg):
        control = msg.data.get("kind") == "control"
        record = {"message_id": msg.message_id, "kind": "control" if control else "gated"}
        if not control:
            save("target-entered.json", record)
            await gate("go-complete")
        with open("effects.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        return {"kind": record["kind"], "done": True}

    start = close = None

asyncio.run(sdk.run_async(on_start=start, on_close=close))
