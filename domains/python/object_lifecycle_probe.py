"""Exercise owner-local C4 operations without sending object bytes in IPC."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
contract = {"purpose": "Check ordinary object lifecycles", "version": 1, "messages": [{
    "message_type": "ObjectExercise", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {"size": 0}, "result": {}},
}]}


async def listed():
    return {item["virtual_path"]: item["size"] for item in (await domain.list_objects())["objects"]}


@domain.handler("exercise", contract)
async def exercise(msg):
    size = msg.data["size"]
    variant = msg.data.get("variant", 0)
    name = f"fixture-{size}.bin"
    pattern = bytes(range(256)) if variant == 0 else bytes(reversed(range(256)))
    before = await listed()
    with open("vfs://" + name, "wb") as file:
        full, rest = divmod(size, len(pattern))
        file.write(pattern * full + pattern[:rest])
        file.flush()
        during = await listed()
    meta = await domain.get_object(name)
    after = await listed()
    digest = hashlib.sha256()
    with open("vfs://" + name, "rb") as file:
        for block in iter(lambda: file.read(262144), b""):
            digest.update(block)
    result = {"before": before, "during": during, "after": after,
              "size": meta["size"], "owner": meta["owner"], "sha256": digest.hexdigest()}
    if msg.data.get("delete"):
        await domain.delete_object(name)
        result["after_delete"] = await listed()
        try:
            await domain.get_object(name)
        except DomainRequestError as exc:
            result["missing"] = {"status": exc.status, "data": exc.data}
    return result


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
