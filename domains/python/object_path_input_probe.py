"""Ordinary C4 lookup: reject a missing value represented as JSON null."""
import asyncio
import hashlib
from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("pathinput")
NAME="reports/sample.bin"
PAYLOAD=b"ordinary C4 lookup control"

@domain.handler("create", {"purpose":"Create one ordinary owned file","version":1,"messages":[{"message_type":"Create","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def create(_):
    with open("vfs://"+NAME,"wb") as f:
        f.write(PAYLOAD)
    return {"name":NAME}

@domain.handler("lookup", {"purpose":"Compare valid name and missing selection","version":1,"messages":[{"message_type":"Lookup","params_schema":{"const":{}},"data_schema":{"enum":[{"name":NAME},{"name":None}]},"result_schema":{"type":"object"},"example":{"params":{},"data":{"name":NAME},"result":{}}}]})
async def lookup(msg):
    name=msg.data["name"]
    try:
        r=await domain.request("kernel.storage","StorageObjectGet",{"virtual_path":name},timeout=5)
    except DomainRequestError as exc:
        return {"status":exc.status,"data":exc.data,"message_id":exc.message_id}
    with open("vfs://"+NAME,"rb") as f:
        digest=hashlib.sha256(f.read()).hexdigest()
    return {"status":r["status"],"message_id":r["message_id"],"data":{k:r["data"][k] for k in ("owner","virtual_path","size")},"sha256":digest}

async def start():
    domain.enable_file_interception()

asyncio.run(domain.run_async(on_start=start))
