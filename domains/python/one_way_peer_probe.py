"""A disposable controller invokes documented lifecycle APIs on one lab peer."""
import asyncio
from atelier_sdk import AtelierDomain

domain = AtelierDomain("labcontroller")
contract = {"purpose": "Exercise normal lifecycle control of one test peer", "version": 1, "messages": [{
    "message_type": "ManagePeer", "params_schema": {"const": {}},
    "data_schema": {"type": "object", "properties": {"operation": {"enum": ["StopDomain", "RestartDomain"]}},
                    "required": ["operation"], "additionalProperties": False},
    "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {"operation": "StopDomain"}, "result": {}},
}]}


@domain.handler("manage", contract)
async def manage(msg):
    result = await domain.request("kernel.supervisor", msg.data["operation"], {"domain": "worker0"}, {}, timeout=12)
    return {"id": result["message_id"], "status": result["status"], "details": result["data"]}


asyncio.run(domain.run_async())
