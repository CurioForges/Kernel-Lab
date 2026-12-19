"""Ordinary SDK worker for a committed route cutover."""
import asyncio
import json
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

generation, folder = sys.argv[1:]
root = Path(folder)
domain = AtelierDomain("worker")
key = "legacy" if generation == "old" else "current"
side = "retire" if generation == "old" else "arrive"


def schema(field):
    return {"type": "object", "required": [field], "additionalProperties": False,
            "properties": {field: {"type": "string"}}}


def add(route):
    result_key = generation + "_result"

    @domain.handler(route, {"purpose": "Qualification route", "version": 1, "messages": [{
        "message_type": "Work", "params_schema": {"const": {}}, "data_schema": schema(key),
        "result_schema": schema(result_key),
        "example": {"params": {}, "data": {key: "sample"}, "result": {result_key: "sample"}},
    }]})
    async def work(msg):
        value = msg.data[key]
        with (root / "route-effects.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps([msg.message_id, generation, route, value]) + "\n")
            out.flush()
            os.fsync(out.fileno())
        return {result_key: value}


add("work")
add(side)
asyncio.run(domain.run_async())
