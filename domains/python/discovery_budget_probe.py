"""Register one legitimate large example without running it."""
import asyncio
import sys

from atelier_sdk import AtelierDomain

domain_name, length = sys.argv[1:]
domain = AtelierDomain(domain_name)

@domain.handler("sample", {
    "purpose": "Synthetic discovery budget fixture",
    "version": 1,
    "messages": [{
        "message_type": "Probe", "params_schema": {"const": {}},
        "data_schema": {"type": "string"}, "result_schema": {"const": {"ok": True}},
        "example": {"params": {}, "data": "x" * int(length), "result": {"ok": True}},
    }],
})
async def sample(msg):
    return {"ok": True}

asyncio.run(domain.run_async())
