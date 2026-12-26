"""Two ordinary concurrent cursor readers in one SDK domain."""
import asyncio
import json
import sys
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

role, directory = sys.argv[1:3]
root = Path(directory)
domain = AtelierDomain(role)
contract = {"purpose":"Compare two independent cursor reads from the same SDK source","version":1,
 "messages":[{"message_type":"ScanPair","params_schema":{"const":{}},"data_schema":{"type":"object"},
 "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{"scans":[]}}}]}

@domain.handler("scan",contract)
async def scan(msg):
    for category in ("alpha","beta"):
        for i in range(6):
            r=await domain.request("kernel.storage","StorageInsert",
                {"record_id":f"{category}-{i}","category":category},{"value":i},timeout=10)
            assert r["status"]=="completed",r
    ready=asyncio.Event()
    async def reader(category):
        await ready.wait()
        cursor=None
        for page in range(3):
            start=time.monotonic_ns()
            r=await domain.request("kernel.storage","StorageQuery",
                {"page":True,"category":category,"limit":2,"cursor":cursor},{},timeout=10)
            end=time.monotonic_ns()
            cursor=r["data"]["next_cursor"]
            entry={"category":category,"page":page,"start_ns":start,"end_ns":end,"receipt":r}
            with (root/"same-source-pages.jsonl").open("a",encoding="utf-8") as f:
                f.write(json.dumps(entry)+chr(10))
        return category
    tasks=[asyncio.create_task(reader(c)) for c in ("alpha","beta")]
    ready.set()
    return {"scans":await asyncio.gather(*tasks)}

asyncio.run(domain.run_async())
