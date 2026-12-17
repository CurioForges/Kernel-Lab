"""Invoke public, explicitly requested lifecycle actions for test-domain names only."""
import asyncio
from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("manager")


@domain.handler("action", {"purpose": "Isolated supervisor contract test", "version": 1, "messages": [{
    "message_type": "Action", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def action(msg):
    data = msg.data
    operations = {"start": domain.supervisor_start, "stop": domain.supervisor_stop,
                  "restart": domain.supervisor_restart, "update": domain.supervisor_update}
    if data["domain"] not in {"worker0", "notdefined"} or data["op"] not in operations:
        raise ValueError("unexpected synthetic lifecycle operation")
    try:
        reply = await operations[data["op"]](data["domain"])
        return {"status": "completed", "result": reply}
    except DomainRequestError as error:
        return {"status": error.status, "result": error.data}


asyncio.run(domain.run_async())
