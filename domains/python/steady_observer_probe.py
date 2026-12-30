"""Record the actual normal observation stream without gating or pressure."""
import asyncio
import json
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("steadyobserver")


@domain.on_observation
def observe(event):
    if event.get("target") in ("worker0.echo", "worker1.echo"):
        with Path("steady-observations.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"received_ns": time.monotonic_ns(), "event": event}) + "\n")


@domain.handler("ready", {"purpose": "Ordinary observation fixture", "version": 1, "messages": [
    {"message_type": "Ready", "params_schema": {"const": {}}, "data_schema": {"const": {}},
     "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]})
async def ready(_):
    return {"ready": True}


async def start():
    await domain.subscribe_observer()
    Path("steady-subscribed").touch(exist_ok=False)


asyncio.run(domain.run_async(on_start=start))
