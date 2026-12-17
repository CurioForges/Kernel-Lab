"""Invoke the documented SDK UpdateDomain and assembly queries for a single Lab target."""
import asyncio
from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("manager")


@domain.handler("exercise", {"purpose": "Read or update the disposable worker via the Supervisor", "version": 1,
    "messages": [{"message_type": "Exercise", "params_schema": {"const": {}},
                  "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
                  "example": {"params": {}, "data": {"operation": "inspect"}, "result": {}}}]})
async def exercise(msg):
    operation = msg.data["operation"]
    if operation == "inspect":
        assembly = await domain.query_runtime(domain="worker0")
        reply = {"domains": [{key: row[key] for key in ("domain_id", "status", "instance_id")}
                             for row in assembly["domains"]]}
    elif operation == "update":
        try:
            reply = await domain.supervisor_update("worker0")
        except DomainRequestError as error:
            return {"status": error.status, "result": error.data}
    elif operation == "stop":
        reply = await domain.supervisor_stop("worker0")
    else:
        raise RuntimeError("invalid test operation")
    return {"status": "completed", "result": reply}


asyncio.run(domain.run_async())
