"""Ordinary log producer and SDK request source for isolated short writer-lock progress."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("lockprogress")
@domain.handler("ready", {"purpose":"Lab readiness","version":1,"messages":[
    {"message_type":"Health","params_schema":{"const":{}},"data_schema":{"const":{}},
     "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def ready(_msg):
    return {"ready":True}

async def gate(label):
    for _ in range(800):
        if Path("gate-"+label).is_file():
            return
        await asyncio.sleep(.025)
    raise RuntimeError("fixture gate deadline: "+label)

async def exercise():
    await gate("emit")
    domain.logger.info("lab-lock-progress-pending")
    for phase in ("held", "drained"):
        await gate(phase)
        reply=await domain.request("target.work","Ephemeral",{},{"marker":phase},timeout=5)
        path=Path("receipt-"+phase+".json")
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(reply),encoding="utf-8")
        tmp.replace(path)

task=None
async def start():
    global task
    task=asyncio.create_task(exercise())

asyncio.run(domain.run_async(on_start=start))
