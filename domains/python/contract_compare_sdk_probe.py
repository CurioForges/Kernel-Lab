"""Public SDK caller for a direct CLI versus SDK contract comparison."""
import asyncio
from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("sdk_client")


@domain.handler("compare", {
    "purpose": "Call an isolated contract fixture over the public SDK", "version": 1,
    "messages": [{"message_type": "Compare", "params_schema": {"const": {}},
                  "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
                  "example": {"params": {}, "data": {}, "result": {}}}],
})
async def compare(msg):
    args = msg.data
    try:
        reply = await domain.request(args["target"], args["kind"], {}, args["input"], timeout=5)
    except DomainRequestError as exc:
        return {"status": exc.status, "data": exc.data, "message_id": exc.message_id}
    return {key: reply[key] for key in ("status", "data", "message_id")}


asyncio.run(domain.run_async())
