"""Stream ordinary public Python VFS objects in bounded chunks."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain

domain = AtelierDomain(sys.argv[1])
CHUNK = 262144

CONTRACT = {"purpose": "Read and write an ordinary object with bounded buffering", "version": 1,
            "messages": [{"message_type": "ObjectSize", "params_schema": {"const": {}},
                          "data_schema": {"enum": [{"size": 1024}, {"size": 268435456}]},
                          "result_schema": {"type": "object"},
                          "example": {"params": {}, "data": {"size": 1024}, "result": {}}}]}


@domain.handler("measure", CONTRACT)
async def measure(message):
    size = message.data["size"]
    name = f"stream-{size}.bin"
    virtual = "vfs://" + name
    written = 0
    with open(virtual, "wb") as out:
        for i, offset in enumerate(range(0, size, CHUNK)):
            seed = hashlib.sha256(f"lab-block-{i:04d}".encode("ascii")).digest()
            block = (seed * (CHUNK // len(seed)))[:min(CHUNK, size - offset)]
            written += out.write(block)
    data = hashlib.sha256()
    read = 0
    with open(virtual, "rb") as inp:
        for block in iter(lambda: inp.read(CHUNK), b""):
            data.update(block)
            read += len(block)
    m = await domain.get_object(name)
    return {"written": written, "read": read, "sha256": data.hexdigest(),
            "metadata": [m["owner"], m["virtual_path"], m["size"]]}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
