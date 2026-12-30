"""Ordinary Python receiver of a nested Node SDK VFS handle."""
import asyncio
import hashlib
import json
from pathlib import Path

from atelier_sdk import AtelierDomain

domain = AtelierDomain("pyfiles")

def contract(kind, example):
    return {"purpose": "Ordinary Python file receiver", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": example, "result": {}}
    }]}

def measure(file):
    payload = file.read()
    return {"owner": file.owner, "path": file.virtual_path, "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest()}

@domain.handler("prepare", contract("Prepare", {}))
async def prepare(_):
    with open("vfs://shared.bin", "wb") as out:
        out.write(b"python-local-control")
    obj = await domain.get_object("shared.bin")
    return {"owner": obj["owner"], "path": obj["virtual_path"], "size": obj["size"]}

@domain.handler("receive", contract("Receive", {"files": []}))
async def receive(msg):
    assert set(msg.data) == {"files"} and len(msg.data["files"]) == 1
    assert set(msg.data["files"][0]) == {"ref"}
    with msg.data["files"][0]["ref"] as remote, open("vfs://shared.bin", "rb") as own:
        result = {"remote": measure(remote), "own": measure(own)}
    with Path("python-received.json").open("x", encoding="utf-8") as out:
        json.dump({"message_id": msg.message_id, "result": result}, out)
    return result

async def start():
    domain.enable_file_interception()

asyncio.run(domain.run_async(on_start=start))
