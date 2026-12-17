"""Generated test domains use only public SDK logging, query and subscriptions."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, folder = sys.argv[1:]
root = Path(folder)
domain = AtelierDomain(role)
prefix = "lab-progress-"


def contract(kind):
    return {"purpose": "Lab progress state evidence", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


if role == "listener":
    @domain.on_log
    def log(row):
        if row.get("message", "").startswith(prefix):
            with (root / "progress-live.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps(row) + "\n")

    @domain.handler("snapshot", contract("Snapshot"))
    async def snapshot(_msg):
        return await domain.query_progress()

    async def start():
        await domain.subscribe_logs()
        (root / "progress-subscribed").touch(exist_ok=False)

else:
    @domain.handler("emit", contract("Emit"))
    async def emit(msg):
        values = dict(msg.data)
        label = values.pop("label")
        domain.logger.info(prefix + label, ephemeral=True, key="shared", **values)
        return {"emitted": label}

    async def start():
        pass


asyncio.run(domain.run_async(on_start=start))
