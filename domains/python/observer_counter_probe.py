"""Record the public observation counters at deterministic business completion boundaries."""
import asyncio
import json
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("counterprobe")


@domain.on_observation
def observe(event):
    if event.get("target") == "worker0.echo" and event.get("status") == "completed":
        row = {"message_id": event["message_id"], "stats": event["stats"], "received_ns": time.monotonic_ns()}
        with Path("counter-observations.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")


@domain.handler("ready", {"purpose": "Observer counter control", "version": 1, "messages": [{
    "message_type": "Ready", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def ready(_msg):
    return {"ready": True}


async def start():
    await domain.subscribe_observer()
    Path("counter-subscribed").touch(exist_ok=False)


asyncio.run(domain.run_async(on_start=start))
