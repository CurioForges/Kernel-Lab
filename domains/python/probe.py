"""Synthetic SDK domain; independent evidence is written outside kernel storage."""
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role, generation, directory = sys.argv[1:4]
root = Path(directory)
domain = AtelierDomain(role)
obj = {"type": "object"}


def append(name, row):
    data = (json.dumps(row) + "\n").encode()
    fd = os.open(root / (role + "-" + name + ".jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        if os.write(fd, data) != len(data):
            raise OSError("short evidence write")
        os.fsync(fd)
    finally:
        os.close(fd)


def contract(name, ds, rs, example, result):
    return {"purpose": name, "version": 1, "messages": [{"message_type": name,
        "params_schema": {"const": {}}, "data_schema": ds, "result_schema": rs,
        "example": {"params": {}, "data": example, "result": result}}]}


if role.startswith("worker"):
    ds = {"type": "object", "required": ["id", "mode"], "additionalProperties": False,
          "properties": {"id": {"type": "string"}, "mode": {"type": "string"}}}
    rs = {"type": "object", "required": ["id", "role", "generation"], "additionalProperties": False,
          "properties": {k: {"type": "string"} for k in ("id", "role", "generation")}}

    @domain.handler("echo", contract("Echo", ds, rs, {"id": "sample", "mode": "echo"},
                                    {"id": "sample", "role": role, "generation": generation}))
    async def echo(msg):
        ident, mode = msg.data["id"], msg.data["mode"]
        append("executions", {"id": ident, "role": role, "generation": generation,
                              "message_id": msg.message_id, "mode": mode})
        if mode == "sleep":
            await asyncio.sleep(120)
        elif mode == "bad_result":
            return {"wrong": 1}
        elif mode == "raise":
            raise RuntimeError("intentional test failure")
        elif mode == "store":
            await domain.storage_insert(ident, "proof", {"id": ident})
        return {"id": ident, "role": role, "generation": generation}

    @domain.handler("read", contract("Read", obj, obj, {}, {}))
    async def read(msg):
        return await domain.storage_query(category="proof", limit=1000)

    @domain.handler("file", contract("File", obj, obj, {"write": False}, {}))
    async def file(msg):
        if msg.data.get("write"):
            with open("vfs://probe.bin", "wb") as f:
                f.write(bytes(range(256)) * 32768)
        meta = await domain.get_object("probe.bin")
        with open("vfs://probe.bin", "rb") as f:
            return {"size": meta["size"], "sha256": hashlib.sha256(f.read()).hexdigest()}
else:
    @domain.handler("batch", contract("Batch", obj, obj, {"n": 1, "concurrency": 1}, {}))
    async def batch(msg):
        n, concurrency = msg.data["n"], msg.data["concurrency"]
        async def one(i):
            target, ident = "worker" + str(i % 2), "load-" + str(i)
            try:
                receipt = await domain.request(target + ".echo", "Echo", {}, {"id": ident, "mode": "echo"}, timeout=60)
                append("receipts", {"id": ident, "target": target, "receipt": receipt})
            except Exception as e:
                append("receipts", {"id": ident, "target": target, "error": repr(e)})
        for start in range(0, n, concurrency):
            await asyncio.gather(*(one(i) for i in range(start, min(n, start + concurrency))))
        return {"submitted": n}


async def start():
    if generation == "held-reject":
        (root / "held-candidate.pid").write_text(str(os.getpid()), encoding="utf-8")
        for _ in range(2400):
            if (root / "reject-candidate").is_file():
                raise RuntimeError("deliberate rejection after startup gate")
            await asyncio.sleep(.005)
        raise RuntimeError("startup gate timed out")
    if generation == "fail":
        raise RuntimeError("intentional candidate failure")
    if role.startswith("worker"):
        domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
