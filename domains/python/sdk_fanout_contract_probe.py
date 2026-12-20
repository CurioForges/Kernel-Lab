"""Public Python SDK witnesses for one fan-out with different receiver contracts."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainExecutionFailed, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
targets = ["accept.work", "reject.work", "alternate.work"]
result_fields = {"accept": ("text", "string"), "reject": ("declined", "string"),
                 "alternate": ("count", "integer"), "issuer": ("children", "array")}

def contract(message, data_key):
    field, kind = result_fields[role]
    value = {"string": "marker", "integer": 6, "array": []}[kind]
    def schema(key, typ):
        return {"type": "object", "properties": {key: {"type": typ}},
                "required": [key], "additionalProperties": False}
    return {"purpose": "Verify target-specific contracts for one fan-out", "version": 1, "messages": [{
        "message_type": message, "params_schema": {"const": {}},
        "data_schema": schema(data_key, "string"), "result_schema": schema(field, kind),
        "example": {"params": {}, "data": {data_key: "marker"}, "result": {field: value}}}]}

def append(name, row):
    with Path(name + ".jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")

if role == "issuer":
    @domain.on_receipt
    def observe(receipt):
        if receipt.get("target") in targets:
            append("receipts", {key: receipt.get(key) for key in
                                ("target", "logical_id", "message_id", "seq", "status", "data")})

    @domain.handler("drive", contract("Drive", "marker"))
    async def drive(msg):
        ids = await domain.send(targets, "Check", {}, msg.data, timeout=6)
        async def result(mid):
            try:
                r = await domain.wait_result(mid, timeout=6)
                return {k: r[k] for k in ("message_id", "status", "data")}
            except DomainRequestError as exc:
                return {"message_id": exc.message_id, "status": exc.status, "data": exc.data}
        return {"children": await asyncio.gather(*(result(mid) for mid in ids))}
else:
    @domain.handler("work", contract("Check", "marker"))
    async def work(msg):
        marker = msg.data["marker"]
        append("dispatches", {"role": role, "message_id": msg.message_id, "marker": marker})
        if role == "reject":
            raise DomainExecutionFailed({"declined": marker})
        return {"text": marker} if role == "accept" else {"count": len(marker)}

asyncio.run(domain.run_async())
