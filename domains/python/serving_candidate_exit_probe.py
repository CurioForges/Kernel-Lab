"""Candidate completes a real call after committed cutover, then independently exits."""
import asyncio
import json
import os
from pathlib import Path
from atelier_sdk import AtelierDomain

root = Path.cwd()
domain = AtelierDomain("worker0")
tasks = set()

def save(name, row):
    p = root / name
    t = p.with_suffix(".tmp")
    t.write_text(json.dumps(row), encoding="utf8")
    t.replace(p)

async def exit_when_released():
    for _ in range(1000):
        if (root / "exit-serving-candidate").exists():
            save("serving-candidate-exit.json", {"pid": os.getpid(), "code": 37})
            os._exit(37)
        await asyncio.sleep(.01)
    raise RuntimeError("fixture gate timeout")

@domain.handler("candidate_only", {"purpose": "Synthetic serving candidate", "version": 1, "messages": [
    {"message_type": "Candidate", "params_schema": {"const": {}}, "data_schema": {"const": {}},
     "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {"pid": 1}}}]})
async def candidate(msg):
    row = {"pid": os.getpid(), "message_id": msg.message_id}
    save("serving-candidate-effect.json", row)
    t = asyncio.create_task(exit_when_released())
    tasks.add(t)
    t.add_done_callback(tasks.discard)
    return row

asyncio.run(domain.run_async())
