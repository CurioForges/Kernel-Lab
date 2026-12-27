"""Ordinary SDK domain issues one real business call when the fixture releases it."""
import asyncio
import json
import os
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("driver")
root = Path.cwd()

@domain.handler("exercise", {"purpose":"Independent business control","version":1,"messages":[
    {"message_type":"Exercise","params_schema":{"const":{}},"data_schema":{"const":{}},
     "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def exercise(_):
    (root / "driver-armed").touch(exist_ok=False)
    for _ in range(2000):
        if (root / "driver-go").exists():
            break
        await asyncio.sleep(.005)
    else:
        raise RuntimeError("fixture gate timeout")
    began = time.monotonic_ns()
    receipt = await domain.request("worker0.echo", "Echo", {}, {"id":"during-control","mode":"echo"}, timeout=5)
    ended = time.monotonic_ns()
    evidence = {"began_ns":began,"ended_ns":ended,"receipt":receipt}
    dest = root / "driver-result.tmp"
    dest.write_text(json.dumps(evidence), encoding="utf-8")
    os.replace(dest, root / "driver-result.json")
    return receipt

asyncio.run(domain.run_async())
