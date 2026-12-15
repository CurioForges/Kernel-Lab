"""Pass ordinary C4 handles between fixture domains; return metadata and digests only."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
path = "shared.bin"
obj = {"type": "object"}


def contract(message, example):
    return {"purpose": "Check interoperable C4 references", "version": 1, "messages": [{
        "message_type": message, "params_schema": {"const": {}}, "data_schema": obj, "result_schema": obj,
        "example": {"params": {}, "data": example, "result": {}},
    }]}


def digest(file):
    h = hashlib.sha256()
    size = 0
    for block in iter(lambda: file.read(262144), b""):
        size += len(block)
        h.update(block)
    return {"owner": file.owner, "path": file.virtual_path, "size": size, "sha256": h.hexdigest()}


@domain.handler("prepare", contract("Prepare", {}))
async def prepare(_):
    unit = b"sender-file" if role == "filesender" else b"receiver-file"
    repetitions = 900000 if role == "filesender" else 1
    with open("vfs://" + path, "wb") as handle:
        handle.write(unit * repetitions)
    meta = await domain.get_object(path)
    return {"size": meta["size"], "owner": meta["owner"]}


@domain.handler("receive", contract("Receive", {"files": []}))
async def receive(msg):
    with msg.data["files"][0]["ref"] as remote, open("vfs://" + path, "rb") as own:
        return {"remote": digest(remote), "own": digest(own)}


@domain.handler("transfer", contract("Transfer", {}))
async def transfer(_):
    with open("vfs://" + path, "rb") as file:
        receipt = await domain.request("filereceiver.receive", "Receive", {},
                                       {"files": [{"ref": file}]}, timeout=15)
    return receipt["data"]


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
