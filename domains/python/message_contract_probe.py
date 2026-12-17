"""Python SDK producer and client used only in the isolated message contract cases."""
import asyncio
import json
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainExecutionFailed, DomainRequestError

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)

OBJECT = {"type": "object"}
INPUTS = {
    "Object": {"type": "object", "properties": {"value": {"type": ["string", "null"]}},
               "required": ["value"], "additionalProperties": False},
    "Primitive": {"type": "integer"},
    "Null": {"type": "null"},
}


def message(kind, example, data, result_schema=OBJECT, result=None):
    return {"message_type": kind, "params_schema": {"const": {}}, "data_schema": data,
            "result_schema": result_schema,
            "example": {"params": {}, "data": example, "result": {} if result is None else result}}


def contract(*messages):
    return {"purpose": "Kernel Lab synthetic contract checks", "version": 1, "messages": list(messages)}


def record(kind, row):
    with (root / f"{kind}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
        f.flush()
        os.fsync(f.fileno())


if role == "provider":
    @domain.handler("incoming", contract(*(message(k, v, INPUTS[k]) for k, v in
                                        [("Object", {"value": None}), ("Primitive", 42), ("Null", None)])))
    async def incoming(msg):
        record("entered", {"id": msg.message_id, "type": msg.message_type, "value": msg.data})
        return {"echo": msg.data}

    @domain.handler("outgoing", contract(message("Run", {"mode": "normal"}, OBJECT,
                                               {"const": {"ok": True}}, {"ok": True})))
    async def outgoing(msg):
        mode = msg.data["mode"]
        record("entered", {"id": msg.message_id, "mode": mode})
        if mode == "business":
            raise DomainExecutionFailed({"custom": "declined", "detail": {"retry": False}})
        if mode == "exception":
            raise ValueError("synthetic fixture exception")
        if mode == "wrong_result":
            return {"ok": "not boolean"}
        if mode == "effect_then_wrong":
            record("effect", {"id": msg.message_id})
            return {"ok": False}
        return {"ok": True}

else:
    @domain.handler("send", contract(message("Send", {}, OBJECT)))
    async def send(msg):
        payload = msg.data
        kwargs = {"data": payload["data"]} if "data" in payload else {}
        try:
            receipt = await domain.request("provider.incoming", payload["type"],
                                           payload.get("params", {}), **kwargs, timeout=5)
        except DomainRequestError as exc:
            receipt = {"status": exc.status, "data": exc.data, "message_id": exc.message_id}
        return {"outcome": receipt}


asyncio.run(domain.run_async())
