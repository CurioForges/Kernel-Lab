"""Ordinary SDK fanout with user-selected fixture targets and duplicate entries."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role=sys.argv[1]
domain=AtelierDomain(role)

def contract(kind):
    return {"purpose":"Normal fanout order and duplicate handling","version":1,"messages":[
        {"message_type":kind,"params_schema":{"const":{}},"data_schema":{"type":"object"},
         "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}

def append(name,row):
    with Path(name+".jsonl").open("a",encoding="utf8") as out:
        out.write(json.dumps(row)+"\n")

if role=="fan_order":
    @domain.on_receipt
    def observe(row):
        if row.get("target") in ("fan_a.work","fan_b.work","fan_c.work"):
            append("fan-order-receipts",{k:row.get(k) for k in ("message_id","target","logical_id","seq","status","data")})

    @domain.handler("drive",contract("Drive"))
    async def drive(msg):
        targets={"unique":["fan_c.work","fan_a.work","fan_b.work"],
                 "duplicate_adjacent":["fan_b.work","fan_b.work","fan_c.work","fan_a.work"],
                 "duplicate_separated":["fan_c.work","fan_b.work","fan_c.work","fan_a.work","fan_b.work"]}[msg.data["variant"]]
        ids=await domain.send(targets,"Work",{},msg.data,timeout=10)
        results=await domain.wait_results(ids,timeout=10)
        return {"requested":targets,"ids":ids,"results":[{k:r[k] for k in ("target","message_id","logical_id","seq","status","data")} for r in results]}
else:
    @domain.handler("work",contract("Work"))
    async def work(msg):
        row={"target":role+".work","message_id":msg.message_id,"input":msg.data}
        append(role+"-entries",row)
        return {"target":row["target"],"echo":msg.data}

asyncio.run(domain.run_async())
