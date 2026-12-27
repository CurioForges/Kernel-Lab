"""A held durable sibling outlives a completed ephemeral query in one SDK fan-out."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role=sys.argv[1]
domain=AtelierDomain(role)
TARGETS=("kernel.runtime","hold_receiver.work")

def contract(kind,params):
    return {"purpose":"Observe terminal ephemeral removal before releasing an ordinary sibling","version":1,"messages":[
        {"message_type":kind,"params_schema":{"const":params},"data_schema":{"const":{}},
         "result_schema":{"type":"object"},"example":{"params":params,"data":{},"result":{}}}]}

def record(name,data):
    with Path(name+".jsonl").open("a",encoding="utf-8") as out:
        out.write(json.dumps(data)+"\n")

async def gate(path):
    for _ in range(1000):
        if Path(path).exists():
            return
        await asyncio.sleep(.01)
    raise TimeoutError("lab gate not released")

if role=="hold_receiver":
    @domain.handler("work",contract("QueryRuntime",{"domain":"hold_receiver"}))
    async def work(msg):
        result={"marker":"held-sibling","domain":msg.params["domain"]}
        record("entered",{"message_id":msg.message_id,"result":result})
        Path("held").touch()
        await gate("release")
        record("effect",{"message_id":msg.message_id,"result":result})
        return result
else:
    @domain.on_receipt
    def observe(r):
        if r.get("target") in TARGETS:
            record("stages",{k:r.get(k) for k in ("message_id","logical_id","seq","target","policy","status","data")})

    @domain.handler("drive",contract("Drive",{}))
    async def drive(_):
        ids=await domain.send(list(TARGETS),"QueryRuntime",{"domain":"hold_receiver"},{},timeout=8)
        ephemeral=await domain.wait_result(ids[0],timeout=8)
        await gate("held")
        live=await domain.request("kernel.runtime","QueryRuntime",{"domain":"hold_receiver"},{},timeout=8)
        record("checkpoint",{"ids":ids,"ephemeral":ephemeral,"probe":live})
        durable=await domain.wait_result(ids[1],timeout=10)
        return {"ids":ids,"ephemeral":ephemeral,"probe":live,"durable":durable}

asyncio.run(domain.run_async())
