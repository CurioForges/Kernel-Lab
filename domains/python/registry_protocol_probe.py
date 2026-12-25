"""Send documented QueryHandlers through the generic public SDK request entry."""
import asyncio
import json
import os
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)
obj = {"type":"object"}

@domain.handler("inspect", {"purpose":"Direct documented registry request", "version":1, "messages":[
    {"message_type":"Inspect", "params_schema":{"const":{}}, "data_schema":obj,
     "result_schema":obj,"example":{"params":{},"data":{},"result":{}}}]})
async def inspect(msg):
    params = msg.data
    receipt = await domain.request("kernel.registry", "QueryHandlers", params, {}, timeout=5)
    helper = await domain.query_handlers(**params)
    record = {"outer_id":msg.message_id,"target":"kernel.registry","message_type":"QueryHandlers",
              "params":params,"receipt":receipt,"helper":helper}
    with (root/"registry-protocol-requests.jsonl").open("a",encoding="utf-8") as out:
        out.write(json.dumps(record)+"\n")
        out.flush()
        os.fsync(out.fileno())
    return record

asyncio.run(domain.run_async())

