"""A Python SDK sender exposes sent IDs and wait results; a gated worker records effects."""
import asyncio
import json
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainExecutionFailed, DomainRequestError

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)
policies = ("Durable", "Volatile", "Ephemeral")
sample = {"id": "example", "outcome": "success"}


def contract(*kinds):
    return {"purpose": "Isolated delivery-stage exercise", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": sample, "result": {}}}
        for kind in kinds]}


def record(path, row):
    with (root / (path + ".jsonl")).open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")
        out.flush()
        os.fsync(out.fileno())


if role == "target":
    @domain.handler("work", contract(*policies))
    async def work(msg):
        row = {"case": msg.data["id"], "id": msg.message_id, "kind": msg.message_type}
        record("entries", row)
        if msg.data.get("repeat_started"):
            for _ in range(1200):
                if (root / "repeat-started").exists():
                    break
                await asyncio.sleep(.005)
            else:
                raise RuntimeError("missing ordinary repeat gate")
            # Actual current message, authenticated owner, same already-reported
            # truthful Started status. No fabricated identity or private frame.
            domain.report_receipt(msg.message_id, "target.work", "started")
            # A normal request on this same SDK transport is a readback barrier.
            result = await domain.storage_query(record_id="not-present")
            assert result["items"] == []
            record("repeated", {"id": msg.message_id, "status": "started", "barrier": result})

        for _ in range(2500):
            if (root / ("release-" + msg.data["id"])).exists():
                break
            await asyncio.sleep(.005)
        else:
            raise RuntimeError("test controller never opened the target gate")
        record("effects", row)
        if msg.data["outcome"] == "failure":
            raise DomainExecutionFailed({"marker": msg.data["id"], "why": "synthetic rejection"})
        return {"marker": msg.data["id"]}

else:
    @domain.on_receipt
    def observe(receipt):
        if receipt.get("target") in ("target.work", "missing.work"):
            record("observed", {key: receipt.get(key) for key in
                                ("message_id", "logical_id", "target", "seq", "status", "data")})

    @domain.handler("drive", contract("Drive"))
    async def drive(msg):
        data = msg.data
        target = "missing.work" if data["outcome"] == "absent" else "target.work"
        mid = await domain.send(target, data["kind"], {}, data, timeout=6)
        record("submitted", {"case": data["id"], "id": mid})
        try:
            reply = await domain.wait_result(mid, timeout=10)
        except DomainRequestError as exc:
            reply = {"message_id": exc.message_id, "status": exc.status, "data": exc.data}
        return {"sent_id": mid, "result": reply}


asyncio.run(domain.run_async())
