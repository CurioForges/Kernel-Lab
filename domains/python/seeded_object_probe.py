"""Public Python SDK virtual-file operations for a bounded seeded schedule."""
import asyncio
import hashlib

from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("seedobjects")


@domain.handler("step", {"purpose": "Perform one scheduled virtual-file operation", "version": 1,
    "messages": [{"message_type": "ObjectStep", "params_schema": {"const": {}},
                  "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
                  "example": {"params": {}, "data": {}, "result": {}}}]})
async def step(msg):
    op, name = msg.data["op"], msg.data["name"]
    if op == "put":
        with open("vfs://" + name, "wb") as stream:
            stream.write(bytes.fromhex(msg.data["hex"]))
        return {"committed": True}
    if op == "delete":
        await domain.delete_object(name)
        return {"deleted": True}
    if op == "list":
        return {"entries": sorted((r["virtual_path"], r["size"])
                                  for r in (await domain.list_objects())["objects"])}
    assert op == "read"
    try:
        obj = await domain.get_object(name)
    except DomainRequestError as exc:
        return {"error": exc.data["error"], "status": exc.status}
    with open("vfs://" + name, "rb") as stream:
        return {"sha256": hashlib.sha256(stream.read()).hexdigest(), "size": obj["size"],
                "owner": obj["owner"], "name": obj["virtual_path"]}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
