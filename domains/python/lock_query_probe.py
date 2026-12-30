"""One ordinary QueryLogs request per test-owned gate, via released Python SDK."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("lockquery")
PREFIX = "lab-lock-query-"


@domain.handler("ready", {"purpose":"Lab query readiness","version":1,"messages":[
    {"message_type":"Health","params_schema":{"const":{}},"data_schema":{"const":{}},
     "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def ready(_msg):
    return {"ready":True}


async def gate(label):
    for _ in range(1200):
        if Path("gate-"+label).is_file():
            return
        await asyncio.sleep(.025)
    raise RuntimeError("fixture gate deadline: "+label)


async def run():
    await gate("seed")
    domain.logger.info(PREFIX+"seed")
    await gate("baseline")
    for phase in ("baseline","during","after"):
        if phase=="during":
            await gate("emit")
            domain.logger.info(PREFIX+"pending")
            await gate("during")
        elif phase=="after":
            await gate("after")
        reply=await domain.request("kernel.logger","QueryLogs",{"keyword":PREFIX,"limit":10},timeout=6)
        path=Path("query-"+phase+".json")
        temporary=path.with_suffix(".tmp")
        temporary.write_text(json.dumps(reply),encoding="utf-8")
        temporary.replace(path)


task=None
async def start():
    global task
    task=asyncio.create_task(run())


asyncio.run(domain.run_async(on_start=start))
