"""Query the real Kernel catalog through the public Python SDK."""
import asyncio
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain(sys.argv[1])
object_schema = {"type": "object"}


@domain.handler("inspect", {"purpose": "Read a synthetic test catalog", "version": 1, "messages": [
    {"message_type": "Inspect", "params_schema": {"const": {}}, "data_schema": object_schema,
     "result_schema": object_schema, "example": {"params": {}, "data": {}, "result": {}}}
]})
async def inspect(msg):
    try:
        listing = await domain.query_handlers(**msg.data)
    except DomainRequestError as exc:
        return {"status": exc.status, "data": exc.data}
    return {"status": "completed", "data": listing}


asyncio.run(domain.run_async())
