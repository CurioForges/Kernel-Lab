"""Candidate startup fault modes, restricted to a synthetic test process."""
import asyncio
import os
import sys
from pathlib import Path

mode, folder = sys.argv[1:]
root = Path(folder)
(root / f"candidate-{mode}.pid").write_text(str(os.getpid()))

if mode == "immediate":
    raise SystemExit(77)

from atelier_sdk import AtelierDomain

domain = AtelierDomain("worker0")
message = {"message_type": "Echo", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
           "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}
if mode == "bad-registration":
    del message["result_schema"]


@domain.handler("echo", {"purpose": "Startup witness", "version": 1, "messages": [message]})
async def echo(_msg):
    return {"candidate_executed": mode}


async def start():
    (root / f"entered-{mode}").touch(exist_ok=False)
    if mode == "start-error":
        raise RuntimeError("lab-start-failure")
    if mode == "withheld-ready":
        await asyncio.sleep(60)


asyncio.run(domain.run_async(on_start=start))
