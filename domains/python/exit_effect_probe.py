"""Isolated business fixture with independently durable, two-step effects."""
import asyncio
import json
import os
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, mode, phase, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)
effect = root / (role + "-effect.log")
entered = root / (role + "-entered.jsonl")
gate = root / (role + "-exit-gate")


def durable_write(path, value):
    with path.open("ab") as out:
        out.write(value)
        out.flush()
        os.fsync(out.fileno())


@domain.handler("apply", {"purpose": "Synthetic two-step effect", "version": 1, "messages": [{
    "message_type": "Apply", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"const": {"effect": "done"}},
    "example": {"params": {}, "data": {}, "result": {"effect": "done"}},
}]})
async def apply(msg):
    durable_write(entered, (json.dumps({"message_id": msg.message_id, "generation": mode}) + "\n").encode())
    if mode == "fresh":
        return {"effect": "done"}
    if phase in {"during_effect", "after_effect_before_reply"}:
        durable_write(effect, b"part-one\n")
    if phase == "after_effect_before_reply":
        durable_write(effect, b"part-two\n")
    deadline = asyncio.get_running_loop().time() + 25
    while not gate.exists():
        if asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError("exit gate not released")
        await asyncio.sleep(.03)
    # Only this isolated domain exits, without returning or running SDK shutdown.
    os._exit(37)


asyncio.run(domain.run_async())
