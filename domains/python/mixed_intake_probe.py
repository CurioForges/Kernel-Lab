"""A bounded mixed-policy lab fixture; reads, never alters, inbound metadata."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)
kinds = ("Durable", "Volatile", "Ephemeral")
targets = ("mixone", "mixtwo", "mixthree")


def contract(*types):
    return {"purpose": "Mixed policy fixture", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}
        for kind in types]}


def record(stream, row):
    with (root / (stream + ".jsonl")).open("a", encoding="utf8") as out:
        out.write(json.dumps(row) + "\n")


if role in targets:
    @domain.handler("work", contract(*kinds))
    async def work(msg):
        row = [msg.message_id, msg.target, msg.message_type, msg.data["label"], msg.source_domain,
               msg._frame["delivery"]]  # Frozen Python SDK has no public delivery property.
        record(role + "-entered", row)
        for _ in range(1200):
            if (root / "mixed-release").exists():
                record(role + "-effect", row)
                return {"label": msg.data["label"]}
            await asyncio.sleep(.01)
        raise TimeoutError("mixed release not observed")
else:
    @domain.on_receipt
    def capture(row):
        if row.get("target") in {t + ".work" for t in targets}:
            record("mixed-stages", [row.get(k) for k in ("message_id", "target", "status", "seq", "logical_id")])

    @domain.handler("batch", contract("Mixed"))
    async def batch(_):
        async def one(t, k):
            name = t + ".work"
            label = t + "-" + k
            mid = await domain.send(name, k, {}, {"label": label}, timeout=8)
            record("mixed-sent", [mid, name, k, label])
            r = await domain.wait_result(mid, timeout=11)
            return [r["message_id"], r["status"], r["data"]["label"]]
        return {"results": await asyncio.gather(*(one(t, k) for t in targets for k in kinds))}


asyncio.run(domain.run_async())
