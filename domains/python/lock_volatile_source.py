"""Submit one named Volatile message per explicit lab-only gate."""
import asyncio
import json
from pathlib import Path

from atelier_sdk import AtelierDomain

domain = AtelierDomain("locksource")


@domain.handler("ready", {"purpose": "Lab source readiness", "version": 1, "messages": [{
    "message_type": "Health", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def ready(_msg):
    return {"ready": True}


async def send_when_armed():
    for label in ("baseline", "during", "after"):
        gate = Path("emit-" + label)
        for _ in range(1200):
            if gate.is_file():
                break
            await asyncio.sleep(.025)
        else:
            raise RuntimeError("lab gate did not open: " + label)
        mid = await domain.send("target.work", "Volatile", {},
                                {"id": label, "outcome": "success"}, timeout=6)
        result = await domain.wait_result(mid, timeout=6)
        record = Path("volatile-result-" + label)
        stage = record.with_suffix(".tmp")
        stage.write_text(json.dumps({"sent": mid, "result": result}), encoding="utf-8")
        stage.replace(record)


task = None


async def start():
    global task
    task = asyncio.create_task(send_when_armed())


asyncio.run(domain.run_async(on_start=start))
