"""Subscribe only on the explicit public test call, after Ready."""
import asyncio
import json
from pathlib import Path

from atelier_sdk import AtelierDomain

domain = AtelierDomain("firstobserver")


@domain.on_observation
def capture(row):
    if row.get("message_type") == "DomainStateSnapshot":
        with Path("first-snapshots.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row["details"]) + "\n")
            out.flush()


@domain.handler("subscribe", {"purpose": "Observe the initial domain snapshot", "version": 1,
    "messages": [{"message_type": "Subscribe", "params_schema": {"const": {}},
    "data_schema": {"const": {}}, "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {}, "result": {"subscribed": True}}}]})
async def subscribe(_):
    current = await domain.request("kernel.runtime", "QueryRuntime", {}, {})
    Path("before-runtime.json").write_text(json.dumps(current["data"]), encoding="utf-8")
    await domain.subscribe_observer()
    return {"subscribed": True}


asyncio.run(domain.run_async())
