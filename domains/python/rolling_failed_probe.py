"""Synthetic Python candidate that fails before advertising readiness."""
import asyncio
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("worker")
data = {"type": "object", "required": ["current"],
        "properties": {"current": {"type": "string"}}, "additionalProperties": False}


@domain.handler("work", {"purpose": "Startup failure control", "version": 1, "messages": [{
    "message_type": "Work", "params_schema": {"const": {}}, "data_schema": data,
    "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {"current": "sample"}, "result": {}},
}]})
async def work(msg):
    (root / "failed-candidate-business-entry").touch(exist_ok=False)
    return {"new_result": msg.data["current"]}


async def start():
    (root / "failed-candidate.pid").write_text(str(os.getpid()), encoding="ascii")
    for _ in range(1000):
        if (root / "allow-candidate-failure").exists():
            (root / "candidate-failure-triggered").touch(exist_ok=False)
            raise RuntimeError("lab candidate on_start rejected")
        await asyncio.sleep(.005)
    raise RuntimeError("lab candidate gate expired")


asyncio.run(domain.run_async(on_start=start))
