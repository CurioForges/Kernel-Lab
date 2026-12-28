"""Disposable ordinary SDK domains for reciprocal rolling updates."""
import asyncio
import json
import os
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role, generation = sys.argv[1:]
domain = AtelierDomain(role)
root = Path.cwd()

def record(name, data):
    tmp = root / (name + ".tmp")
    with tmp.open("w", encoding="utf8") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(root / name)

@domain.handler("go", {"purpose": "Ordinary reciprocal update witness", "version": 1, "messages": [{
    "message_type": "Go", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def go(msg):
    if "spec" not in msg.data:
        row = {"pid": os.getpid(), "generation": generation, "message_id": msg.message_id}
        record(role + "-" + generation + "-health-" + msg.data["label"] + ".json", row)
        return row
    assert generation == "old"
    other = "recipb" if role == "recipa" else "recipa"
    ident = await domain.send("kernel.supervisor", "UpdateDomain", {"domain": other, "spec": msg.data["spec"]}, {}, timeout=12)
    record(role + "-accepted.json", {"message_id": ident, "source": role, "target": other, "outer": msg.message_id, "pid": os.getpid()})
    result = await domain.wait_result(ident, timeout=20)
    return {"id": ident, "status": result["status"], "data": result["data"]}

async def start():
    if generation == "new":
        record(role + "-candidate.json", {"pid": os.getpid(), "generation": generation})
        for _ in range(3000):
            if (root / "release-reciprocal").exists():
                return
            await asyncio.sleep(.005)
        raise RuntimeError("candidate gate timeout")

asyncio.run(domain.run_async(on_start=start))
