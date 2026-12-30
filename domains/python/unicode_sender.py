"""Send ordinary business data with the public Python SDK."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("sender")
obj = {"type": "object"}
samples = [
    "ordinary-ascii",
    "\u6c49\u5b57-\u00e9",
    "\U0001f642-e\u0301",
    "one\n\u5b57\r\ntwo",
    "ordinary-after",
]


@domain.handler("send", {"purpose": "Public Unicode round trip", "version": 1, "messages": [{
    "message_type": "Send", "params_schema": {"const": {}}, "data_schema": obj,
    "result_schema": obj, "example": {"params": {}, "data": {}, "result": {"calls": 5}},
}]})
async def send(_msg):
    with (root / "unicode-receipts.jsonl").open("w", encoding="utf-8") as evidence:
        for value in samples:
            reply = await domain.request("worker0.echo", "Echo", {}, {"id": value, "mode": "echo"}, timeout=8)
            evidence.write(json.dumps({"sent": value, "receipt": reply}, ensure_ascii=False) + "\n")
            evidence.flush()
    return {"calls": len(samples)}


asyncio.run(domain.run_async())
