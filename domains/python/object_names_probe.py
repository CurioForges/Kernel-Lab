"""Create a few ordinary C4 names using the public Python SDK."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain

domain = AtelierDomain(sys.argv[1])
FILES = {"plain.bin": b"one", "reports/daily.bin": b"two-two", "reports/\u96ea-01.bin": b"three-three"}
SHAPE = {"type": "object"}


@domain.handler("exercise", {"purpose": "Check ordinary C4 names", "version": 1, "messages": [{
    "message_type": "ObjectNames", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": SHAPE, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def exercise(_):
    for name, payload in FILES.items():
        with open("vfs://" + name, "wb") as file:
            file.write(payload)
    got = {}
    for name in FILES:
        item = await domain.get_object(name)
        with open("vfs://" + name, "rb") as file:
            got[name] = [item["owner"], item["virtual_path"], item["size"],
                         hashlib.sha256(file.read()).hexdigest()]
    listed = [[r["owner"], r["virtual_path"], r["size"]] for r in (await domain.list_objects())["objects"]]
    return {"get_and_read": got, "list": listed}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
