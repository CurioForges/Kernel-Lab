"""An isolated ordinary SDK worker with one gated self-exit."""
import asyncio
import json
import os
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

role = sys.argv[1]
root = Path.cwd()
assigned = [os.environ[name] for name in ("ATELIER_IPC_IN", "ATELIER_IPC_OUT")]
(root / "endpoint-private.json").write_text(json.dumps(assigned), encoding="utf-8")
del assigned
service = AtelierDomain(role)

@service.handler("work", {"purpose":"Owned fixture endpoint lifetime", "version":1, "messages":[{"message_type":"Work","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def work(msg):
    tmp=root / "entry.tmp"
    tmp.write_text(json.dumps({"message_id":msg.message_id,"pid":os.getpid()}), encoding="utf-8")
    tmp.replace(root / "entry.json")
    deadline=asyncio.get_running_loop().time()+20
    while not (root / "exit-gate").exists():
        if asyncio.get_running_loop().time()>deadline: raise TimeoutError("fixture gate not released")
        await asyncio.sleep(.03)
    os._exit(37)

asyncio.run(service.run_async())
