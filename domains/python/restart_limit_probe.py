"""One disposable process lifetime, captured independently before intentional exit."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)


@domain.handler("health", {"purpose": "Native bounded restart witness", "version": 1, "messages": [{
    "message_type": "Health", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def health(_msg):
    return {"pid": os.getpid()}


def record(phase):
    with Path(role + "-lifetimes.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"pid": os.getpid(), "ns": time.monotonic_ns(), "phase": phase}) + "\n")
        out.flush()
        os.fsync(out.fileno())


async def stop_self():
    record("started")
    await asyncio.sleep(.15)
    record("exit_requested")
    os._exit(72)


async def start():
    asyncio.create_task(stop_self())


asyncio.run(domain.run_async(on_start=start))
