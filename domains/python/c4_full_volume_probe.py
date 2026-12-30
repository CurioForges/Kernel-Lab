"""Write, read, and restart solely through the public C4 environment."""
import asyncio
import hashlib
import os
from atelier_sdk import AtelierDomain

domain = AtelierDomain("c4full")

def contract(kind):
    return {"purpose": "Exercise an isolated bounded C4 store", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}
    }]}

@domain.handler("write", contract("Put"))
async def write(msg):
    phase = msg.data["phase"]
    payload = {"baseline": b"previous-confirmed", "full": b"z" * (256 * 1024), "recovered": b"fresh-confirmed"}[phase]
    with open("vfs://" + phase + ".bin", "wb") as f:
        assert f.write(payload) == len(payload)
        f.flush()
    return {"size": len(payload), "pid": os.getpid()}

@domain.handler("inspect", contract("Inspect"))
async def inspect(_msg):
    items = (await domain.list_objects())["objects"]
    digests = {}
    for item in items:
        name = item["virtual_path"]
        with open("vfs://" + name, "rb") as f:
            digests[name] = hashlib.sha256(f.read()).hexdigest()
    return {"digests": digests, "pid": os.getpid()}

@domain.handler("exit_fixture", contract("ExitFixture"))
async def exit_fixture(_msg):
    os._exit(29)

async def start():
    domain.enable_file_interception()

asyncio.run(domain.run_async(on_start=start))
