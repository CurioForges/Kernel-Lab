"""A synthetic domain issues a documented lifecycle operation on itself."""
import asyncio
import os
import sys
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
contract = {"purpose": "Independent self-management witness", "version": 1, "messages": [{
    "message_type": "ManageSelf", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]}


@domain.handler("go", contract)
async def go(msg):
    command = msg.data.get("command")
    if not command:
        return {"pid": os.getpid()}
    assert command in ("StopDomain", "RestartDomain")
    result = await domain.request("kernel.supervisor", command, {"domain": role}, {}, timeout=12)
    return {"pid": os.getpid(), "supervisor_status": result["status"]}


asyncio.run(domain.run_async())
