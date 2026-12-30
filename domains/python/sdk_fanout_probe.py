"""Public Python SDK fan-out issuer and independent local target witnesses."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainExecutionFailed, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)


def contract(*kinds):
    return {"purpose": "Verify independent results inside one SDK fan-out", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}
        for kind in kinds]}


def append(name, row):
    with Path(name + ".jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")


if role == "fan_source":
    @domain.on_receipt
    def observe(receipt):
        if receipt.get("target") in ("fan_ok.work", "fan_fail.work"):
            append("fan-receipts", {key: receipt.get(key) for key in
                                     ("target", "logical_id", "message_id", "seq", "status", "data")})

    @domain.handler("drive", contract("Drive"))
    async def drive(msg):
        ids = await domain.send(["fan_ok.work", "fan_fail.work"], msg.data["kind"], {}, msg.data, timeout=6)
        async def terminal(mid):
            try:
                reply = await domain.wait_result(mid, timeout=6)
                return {k: reply[k] for k in ("message_id", "target", "status", "data")}
            except DomainRequestError as exc:
                return {"message_id": exc.message_id, "status": exc.status, "data": exc.data}
        return {"ids": ids, "results": await asyncio.gather(*(terminal(mid) for mid in ids))}
else:
    @domain.handler("work", contract("Durable", "Volatile", "Ephemeral"))
    async def work(msg):
        row = {"role": role, "kind": msg.message_type, "id": msg.message_id, "input": msg.data}
        append(role + "-entries", row)
        reply = {"role": role, "echo": msg.data}
        if role == "fan_fail":
            raise DomainExecutionFailed(reply)
        append(role + "-effects", row)
        return reply

asyncio.run(domain.run_async())
