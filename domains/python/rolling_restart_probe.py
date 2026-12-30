"""Synthetic rolling workers with disjoint request and result contracts."""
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


def schema(name):
    return {"type": "object", "required": [name], "additionalProperties": False,
            "properties": {name: {"type": "string"}}}


def record(stage, msg):
    row = {"id": msg.message_id, "generation": generation, "input": msg.data[key], "pid": os.getpid()}
    with (root / f"{generation}-{stage}.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")
        out.flush()
        os.fsync(out.fileno())


async def gate(name):
    for _ in range(3000):
        if (root / name).exists():
            return
        await asyncio.sleep(0.005)
    raise RuntimeError("fixture gate timed out: " + name)


@domain.handler("work", {"purpose": "Rolling contract test", "version": 1, "messages": [{
    "message_type": "Work", "params_schema": {"const": {}}, "data_schema": schema(key),
    "result_schema": schema(generation + "_result"),
    "example": {"params": {}, "data": {key: "sample"}, "result": {generation + "_result": "sample"}},
}]})
async def work(msg):
    record("entered", msg)
    if generation == "old" and msg.data[key] == "held":
        await gate("release-old")
    record("effect", msg)
    return {generation + "_result": msg.data[key]}


async def start():
    if generation == "new":
        with (root / "new-starts.jsonl").open("a", encoding="utf8") as f:
            f.write(json.dumps({"pid": os.getpid()}) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if not (root / "candidate-ready").exists():
            (root / "candidate-at-start").touch(exist_ok=False)
            await gate("candidate-ready")


asyncio.run(domain.run_async(on_start=start))
