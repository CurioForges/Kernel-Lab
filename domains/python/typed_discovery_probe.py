"""Ordinary Python SDK registration with distinct typed contracts."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

name, phase, root = sys.argv[1:4]
domain = AtelierDomain(name)
version = int(phase)


def install(handler, kinds):
    def entry(kind):
        data = {"token": kind}
        result = {"handler": handler, "kind": kind, "version": version}
        return {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"const": data},
                "result_schema": {"const": result}, "example": {"params": {}, "data": data, "result": result}}

    @domain.handler(handler, {"purpose": handler + " fixture v" + phase, "version": version,
                               "messages": [entry(kind) for kind in kinds]})
    async def handle(msg):
        result = {"handler": handler, "kind": msg.message_type, "version": version}
        row = {"id": msg.message_id, "data": msg.data, "result": result}
        with (Path(root) / "entered.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")
        return result


install("primary", ["First"] if version == 1 else ["First", "Second"])
if version in (2, 3):
    install("aux", ["Aux"] if version == 2 else ["Aux", "Extra"])
asyncio.run(domain.run_async())
