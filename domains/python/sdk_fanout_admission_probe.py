"""Normal SDK send to good and refused siblings; no raw transport."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
good, strict, absent = "fan_good.work", "fan_strict.work", "fan_absent.work"


def contract(kind, key):
    return {"purpose": "Observe independently admitted siblings", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}},
        "data_schema": {"type": "object", "properties": {key: {"type": "string"}}, "required": [key]},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {key: "ok"}, "result": {}}}]}


def append(name, row):
    with Path(name + ".jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row) + "\n")


if role == "fan_issuer":
    @domain.on_receipt
    def receipt(row):
        if row.get("target") in (good, strict, absent):
            append("receipts", {k: row.get(k) for k in
                                ("message_id", "logical_id", "seq", "target", "status", "data")})

    @domain.handler("drive", contract("Drive", "marker"))
    async def drive(msg):
        target = {"absent": absent, "strict": strict}[msg.data["refused"]]
        targets = [target, good] if msg.data["order"] == "before" else [good, target]
        payload = {"marker": msg.data["marker"]}
        if msg.data.get("control"):
            targets = [strict]
            payload = {"required_text": msg.data["marker"]}
        ids = await domain.send(targets, "Work", {}, payload, timeout=6)

        async def result(mid):
            try:
                row = await domain.wait_result(mid, timeout=6)
                return {k: row[k] for k in ("message_id", "status", "data")}
            except DomainRequestError as exc:
                return {"message_id": exc.message_id, "status": exc.status, "data": exc.data}

        return {"targets": targets, "results": await asyncio.gather(*(result(mid) for mid in ids))}
else:
    key = "marker" if role == "fan_good" else "required_text"

    @domain.handler("work", contract("Work", key))
    async def work(msg):
        row = {"target": role + ".work", "message_id": msg.message_id, "marker": msg.data[key]}
        append("entries", row)
        return {"marker": row["marker"]}

asyncio.run(domain.run_async())
