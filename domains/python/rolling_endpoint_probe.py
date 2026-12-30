"""Test-only candidate that listens on a loopback endpoint and rejects startup."""
import asyncio
import json
import os
import socket
from pathlib import Path

from atelier_sdk import AtelierDomain

domain = AtelierDomain("worker0")

@domain.handler("echo", {"purpose": "Unready test candidate", "version": 1, "messages": [{
    "message_type": "Echo", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def echo(_msg):
    raise AssertionError("rejected candidate must not receive business calls")


listener = socket.socket()


async def start():
    if os.name == "nt":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    temp = Path("rejected-endpoint.tmp")
    temp.write_text(json.dumps({"pid": os.getpid(), "port": listener.getsockname()[1]}))
    temp.replace("rejected-endpoint.json")
    for _ in range(400):
        if Path("reject-endpoint").exists():
            raise RuntimeError("test endpoint candidate refused startup")
        await asyncio.sleep(.02)
    raise RuntimeError("test endpoint gate timed out")


asyncio.run(domain.run_async(on_start=start))