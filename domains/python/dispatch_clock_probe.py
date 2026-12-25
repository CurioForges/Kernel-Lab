"""Measure bounded ordinary dispatch from source and actual target entry."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

root=Path(sys.argv[1])
domain=AtelierDomain("dispatchclock")
obj={"type":"object"}
events=[]

@domain.on_receipt
def observe(receipt):
    if receipt.get("target")=="timed.work":
        events.append({"observed_ns":time.monotonic_ns(),"receipt":dict(receipt)})

@domain.handler("drive",{"purpose":"Independent source timer","version":1,"messages":[
    {"message_type":"Drive","params_schema":{"const":{}},"data_schema":obj,
     "result_schema":obj,"example":{"params":{},"data":{"label":"sample","held":False},"result":{}}}]})
async def drive(msg):
    submitted=time.monotonic_ns()
    reply=await domain.request("timed.work","Work",{},msg.data,timeout=6)
    done=time.monotonic_ns()
    record={"outer_id":msg.message_id,"request":msg.data,"submit_ns":submitted,"done_ns":done,
            "result":reply,"observations":[x for x in events if x["receipt"]["message_id"]==reply["message_id"]]}
    with (root/"dispatch-source.jsonl").open("a",encoding="utf-8") as out:
        out.write(json.dumps(record)+"\n")
        out.flush()
        os.fsync(out.fileno())
    return record

asyncio.run(domain.run_async())

