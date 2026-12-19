"""Exercise the public SDK from an isolated test domain without a durable outer call."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("logtransfer")
prefix = "lab-transfer-proof-"


@domain.handler("ping", {"purpose": "Prove this test domain is registered", "version": 1, "messages": [{
    "message_type": "Ping", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {"ping": True}},
}]})
async def ping(_msg):
    return {"ping": True}


async def exercise():
    domain.logger.info(prefix + "baseline")
    for gate in ("emit", "before", "after"):
        for _ in range(3000):
            if (root / (gate + ".go")).exists():
                break
            await asyncio.sleep(0.02)
        else:
            return
        if gate == "emit":
            domain.logger.info(prefix + "pending")
            continue
        result = await domain.query_logs(keyword=prefix, limit=20)
        tmp = root / (gate + ".tmp")
        tmp.write_text(json.dumps(result), encoding="utf-8")
        tmp.replace(root / (gate + ".json"))


async def main():
    async with asyncio.TaskGroup() as tasks:
        def launch():
            tasks.create_task(exercise())
        await domain.run_async(on_start=launch)


asyncio.run(main())
