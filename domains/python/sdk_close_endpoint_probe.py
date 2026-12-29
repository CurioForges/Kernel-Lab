"""Observe the exact Python SDK-owned endpoints across ordinary shutdown."""
import asyncio
import json
import os
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)

@domain.handler("echo", {"purpose": "Normal close endpoint control", "version": 1, "messages": [{
    "message_type": "CloseEndpointEcho", "params_schema": {"const": {}},
    "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {}, "result": {}},
}]})
async def echo(msg):
    with Path("close-endpoint-effects.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"id": msg.message_id, "data": msg.data, "pid": os.getpid()}) + "\n")
    return msg.data

def publish(name, data):
    p = Path(name + ".tmp")
    p.write_text(json.dumps(data), encoding="utf-8")
    p.replace(name)

def sample(fds):
    values = {}
    for name, fd in fds.items():
        try:
            status = os.fstat(fd)
            values[name] = {"open": True, "mode": status.st_mode}
        except OSError as exc:
            values[name] = {"open": False, "errno": exc.errno}
    return {"pid": os.getpid(), "endpoints": values, "reader_alive": domain._read_thread.is_alive()}

fds = {}
task = None
async def gate():
    for _ in range(500):
        if Path("close-endpoint-release").is_file():
            domain.shutdown()
            return
        await asyncio.sleep(.02)
    raise RuntimeError("normal shutdown request missing")

async def start():
    global task
    if role == "subject":
        before = await domain.request("peer.echo", "CloseEndpointEcho", data={"token": "before"}, timeout=5)
        fds.update(read=domain._read_pipe.fileno(), write=domain._write_pipe.fileno())
        assert fds["read"] != fds["write"]
        publish("close-endpoint-before.json", {"reply": before, "sample": sample(fds), "fds": fds})
        task = asyncio.create_task(gate())

async def close():
    if role == "subject":
        publish("close-endpoint-onclose.json", sample(fds))

async def main():
    await domain.run_async(on_start=start, on_close=close)
    if role == "subject":
        # Keep the real SDK object alive and let the ordinary event loop schedule
        # cleanup. No explicit endpoint close or garbage collection by the fixture.
        await asyncio.sleep(.1)
        publish("close-endpoint-returned.json", sample(fds))

asyncio.run(main())
