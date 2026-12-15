"""Save only authoritative DomainStateSnapshot events from the public SDK subscription."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("witness")


@domain.on_observation
def on_snapshot(row):
    if row.get("message_type") == "DomainStateSnapshot":
        with Path("lifecycle-snapshots.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row["details"]) + "\n")


@domain.handler("ready", {"purpose": "Lifecycle test observer", "version": 1, "messages": [{
    "message_type": "Ready", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def ready(_msg):
    return {"subscribed": True}


async def start():
    await domain.subscribe_observer()


asyncio.run(domain.run_async(on_start=start))
