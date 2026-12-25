"""Request a single specified ordinary rolling update through the public SDK."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

domain=AtelierDomain("manager")

@domain.handler("update",{"purpose":"Isolated worker update","version":1,"messages":[{
    "message_type":"Update","params_schema":{"const":{}},"data_schema":{"const":{}},
    "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def update(_):
    spec=json.loads(Path("new.json").read_text("utf-8"))
    assert spec["domain_id"]=="worker"
    try:
        result=await domain.supervisor_update("worker",spec=spec)
        return {"status":"completed","result":result}
    except DomainRequestError as exc:
        return {"status":exc.status,"result":exc.data}

asyncio.run(domain.run_async())
