"""Ordinary public SDK registration, with a single handler name parameter."""
import asyncio
import json
import os
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain, DomainRequestError

name, output = sys.argv[1:]
domain = AtelierDomain("nameprobe")
schema = {"type": "object", "additionalProperties": False}

@domain.handler(name, {"purpose": "Public registration control", "version": 1,
    "messages": [{"message_type": "Check", "params_schema": schema, "data_schema": schema,
                  "result_schema": schema, "example": {"params": {}, "data": {}, "result": {}}}]})
async def check(message):
    return {}

try:
    asyncio.run(domain.run_async())
except DomainRequestError as error:
    with Path(output).open("x", encoding="utf-8") as file:
        json.dump({"pid": os.getpid(), "status": error.status, "data": error.data}, file)
    raise
