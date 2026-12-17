"""Independent C4 callers with monotonic operation intervals."""
import asyncio
import sys
import time
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainRequestError

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)
OWNER = "raceowner"


@domain.handler("operate", {"purpose": "Bounded C4 reconciliation fixture", "version": 1, "messages": [{
    "message_type": "ObjectRace", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def operate(msg):
    name, op = msg.data["name"], msg.data["op"]
    if op == "seed":
        with open("vfs://" + name, "wb") as file:
            file.write(b"old" * 1024)
        return {"seeded": True}
    if op == "list":
        return {"index": sorted((i["virtual_path"], i["size"])
                                for i in (await domain.list_objects(owner=OWNER))["objects"])}
    file = None
    if op == "put":
        file = open("vfs://" + name, "wb")
        file.write(b"new-payload" * 1024)
        file.flush()
    (root / f"{name}-{op}.armed").touch(exist_ok=False)
    deadline = time.monotonic() + 5
    while not (root / f"{name}.go").is_file():
        if time.monotonic() >= deadline:
            raise RuntimeError("race fixture gate expired")
        await asyncio.sleep(.001)
    started = time.monotonic_ns()
    result = {"status": "completed"}
    try:
        if op == "put":
            file.close()
        elif op == "get":
            meta = await domain.get_object(name, owner=OWNER)
            result.update(name=meta["virtual_path"], size=meta["size"], owner=meta["owner"])
        elif op == "delete":
            await domain.delete_object(name, owner=OWNER)
        else:
            raise AssertionError(op)
    except DomainRequestError as exc:
        result = {"status": exc.status, "error": exc.data.get("error")}
    result.update(start=started, end=time.monotonic_ns())
    return result


async def start():
    if role == OWNER:
        domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
