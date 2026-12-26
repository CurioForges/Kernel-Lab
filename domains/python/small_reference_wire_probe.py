"""Observe real ordinary C4 submission/delivery bytes without changing them."""
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role, root = sys.argv[1], Path(sys.argv[2])
domain = AtelierDomain(role)
name = "small.bin"

# Observe only the real source write and receiver endpoint reads; preserve the
# original bytes and return values. The read observer reconstructs the actual
# newline-terminated unit even if the OS splits or combines reads.
class WriteWitness:
    def __init__(self, pipe):
        self.pipe = pipe

    def write(self, raw):
        count = self.pipe.write(raw)
        frame = json.loads(raw)
        if frame.get("frame_type") == "send" and frame.get("targets") == ["smallreceiver.receive"]:
            assert count == len(raw)
            with (root / "wire-send.bin").open("xb") as out:
                out.write(raw)
        return count

    def __getattr__(self, name):
        return getattr(self.pipe, name)

if role == "smallsender":
    domain._write_pipe = WriteWitness(domain._write_pipe)
else:
    real_read = os.read
    receive_fd = domain._read_pipe.fileno()
    buffer = bytearray()

    def witness_read(fd, n):
        raw = real_read(fd, n)
        if fd == receive_fd:
            buffer.extend(raw)
            while b"\n" in buffer:
                end = buffer.index(b"\n") + 1
                line = bytes(buffer[:end])
                del buffer[:end]
                if line.strip():
                    frame = json.loads(line)
                    if frame.get("frame_type") == "deliver" and frame.get("target") == "smallreceiver.receive":
                        with (root / "wire-deliver.bin").open("xb") as out:
                            out.write(line)
        return raw

    os.read = witness_read



def contract(kind, example):
    return {"purpose": "Measure a small C4 reference in its receiving domain", "version": 1,
            "messages": [{"message_type": kind, "params_schema": {"const": {}},
                          "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
                          "example": {"params": {}, "data": example, "result": {}}}]}


def measure(handle):
    h = hashlib.sha256()
    count = 0
    for block in iter(lambda: handle.read(73), b""):
        h.update(block)
        count += len(block)
    return {"owner": handle.owner, "path": handle.virtual_path, "size": count, "sha256": h.hexdigest()}


@domain.handler("prepare", contract("Prepare", {}))
async def prepare(_):
    data = bytes(range(256)) * 4 if role == "smallsender" else b"unrelated-local-control"
    with open("vfs://" + name, "wb") as out:
        out.write(data)
    meta = await domain.get_object(name)
    return {"owner": meta["owner"], "path": meta["virtual_path"], "size": meta["size"]}


@domain.handler("receive", contract("Receive", {"file": None}))
async def receive(msg):
    assert role == "smallreceiver"
    with msg.data["file"] as remote, open("vfs://" + name, "rb") as own:
        result = {"remote": measure(remote), "own": measure(own)}
    with (root / "small-receiver.json").open("x", encoding="utf-8") as out:
        json.dump({"message_id": msg.message_id, "result": result}, out)
    for _ in range(500):
        if (root / "small-release").is_file():
            return result
        await asyncio.sleep(.01)
    raise RuntimeError("receiver observation gate timed out")


@domain.handler("transfer", contract("Transfer", {}))
async def transfer(msg):
    assert role == "smallsender"
    with open("vfs://" + name, "rb") as source:
        receipt = await domain.request("smallreceiver.receive", "Receive", {}, {"file": source}, timeout=8)
    record = {"outer_id": msg.message_id, "result": receipt}
    with (root / "small-sender.json").open("x", encoding="utf-8") as out:
        json.dump(record, out)
    return record


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
