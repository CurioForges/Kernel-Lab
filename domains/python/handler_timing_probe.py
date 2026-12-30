"""Fixture measures its actual handler execution, not kernel latency."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("timed")
ds = {"type": "object", "required": ["label", "held"], "additionalProperties": False,
      "properties": {"label": {"type": "string"}, "held": {"type": "boolean"}}}
rs = {"type": "object", "required": ["label"], "additionalProperties": False,
      "properties": {"label": {"type": "string"}}}


def record(stage, msg, ns):
    with (root / "handler-timing.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"stage": stage, "message_id": msg.message_id,
                            "label": msg.data["label"], "monotonic_ns": ns}) + "\n")
        f.flush()
        os.fsync(f.fileno())


@domain.handler("work", {"purpose": "Independent handler timer", "version": 1, "messages": [{
    "message_type": "Work", "params_schema": {"const": {}}, "data_schema": ds,
    "result_schema": rs, "example": {"params": {}, "data": {"label": "example", "held": False},
                                     "result": {"label": "example"}}}]})
async def work(msg):
    start = time.monotonic_ns()
    record("entry", msg, start)
    if msg.data["held"]:
        deadline = time.monotonic() + 8
        while not (root / "release-timed").exists():
            if time.monotonic() > deadline:
                raise RuntimeError("fixture gate expired")
            await asyncio.sleep(.01)
    result = {"label": msg.data["label"]}
    record("return", msg, time.monotonic_ns())
    return result


asyncio.run(domain.run_async())
