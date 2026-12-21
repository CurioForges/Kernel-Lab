"""Send ordinary owner-specific VFS references between isolated Lab domains."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
name = "shared.bin"


def contract(kind, example):
    return {"purpose": "Verify owner-specific resolution of same-name C4 objects", "version": 1,
            "messages": [{"message_type": kind, "params_schema": {"const": {}},
                          "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
                          "example": {"params": {}, "data": example, "result": {}}}]}


def describe(handle):
    data = handle.read()
    return {"owner": handle.owner, "path": handle.virtual_path, "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


@domain.handler("prepare", contract("Prepare", {}))
async def prepare(_):
    with open("vfs://" + name, "wb") as handle:
        handle.write(("bytes:" + role).encode("ascii"))
    with open("vfs://" + name, "rb") as handle:
        return describe(handle)


@domain.handler("receive", contract("Receive", {"file": {}}))
async def receive(msg):
    with msg.data["file"] as remote, open("vfs://" + name, "rb") as own:
        return {"remote": describe(remote), "own": describe(own)}


@domain.handler("transfer", contract("Transfer", {}))
async def transfer(_):
    with open("vfs://" + name, "rb") as handle:
        mid = await domain.send("c4destination.receive", "Receive", {}, {"file": handle}, timeout=10)
        result = await domain.wait_result(mid, timeout=10)
    return {"sent_id": mid, "result": result}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
