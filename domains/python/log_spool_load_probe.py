"""Generate a bounded series of ordinary SDK logs independently of business RPC."""
import asyncio
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("logload")
prefix = "lab-lock-record-"


@domain.handler("history", {"purpose": "Read historical log pages after the lock is released", "version": 1,
    "messages": [{"message_type": "History", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
                  "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]})
async def history(msg):
    return await domain.query_logs(keyword=prefix, limit=2000, **msg.data)


async def start():
    async def produce():
        (root / "generator-ready").touch(exist_ok=False)
        for _ in range(2500):
            if (root / "begin-bounded-emission").exists():
                break
            await asyncio.sleep(.01)
        else:
            return
        for index in range(12500):
            domain.logger.info(f"{prefix}{index:05d}")
        (root / "emission-returned").touch(exist_ok=False)

    await produce()


asyncio.run(domain.run_async(on_start=start))
