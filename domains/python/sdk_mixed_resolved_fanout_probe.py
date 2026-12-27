"""One ordinary SDK send to the public topology query and a distinct lab receiver."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
TARGETS = ("kernel.runtime", "mixed_receiver.work")
def contract(kind, params):
    return {"purpose": "Test one mixed resolved policy fan-out", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": params}, "data_schema": {"const": {}},
         "result_schema": {"type": "object"}, "example": {"params": params, "data": {}, "result": {}}}]}

def record(name, data):
    with Path(name + ".jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(data) + "\n")

if role == "mixed_receiver":
    @domain.handler("work", contract("QueryRuntime", {"domain": "mixed_receiver"}))
    async def work(msg):
        result = {"marker": "lab receiver", "domain": msg.params["domain"]}
        record("mixed-executed", {"message_id": msg.message_id, "delivery": msg.delivery, "result": result})
        return result
else:
    @domain.on_receipt
    def observe(receipt):
        if receipt.get("target") in TARGETS:
            record("mixed-receipts", {k: receipt.get(k) for k in
                   ("message_id", "logical_id", "seq", "target", "policy", "status", "data")})

    @domain.handler("drive", contract("Drive", {}))
    async def drive(msg):
        ids = await domain.send(list(TARGETS), "QueryRuntime", {"domain": "mixed_receiver"}, {}, timeout=8)
        results = await asyncio.gather(*(domain.wait_result(mid, timeout=8) for mid in ids))
        return {"ids": ids, "results": results}

asyncio.run(domain.run_async())
