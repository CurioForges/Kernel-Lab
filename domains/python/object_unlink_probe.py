"""Ordinary SDK deletes within the caller's own object namespace."""
import asyncio
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
name = "shared.bin"
contract = {"purpose": "Exercise public owner-local object operations", "version": 1, "messages": [{
    "message_type": "OwnerObject", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {"op": "put"}, "result": {}},
}]}


@domain.handler("exercise", contract)
async def exercise(msg):
    op = msg.data["op"]
    if op == "put":
        with open("vfs://" + name, "wb") as stream:
            stream.write(role.encode("ascii"))
        return {"written": True}
    if op == "delete":
        try:
            return await domain.delete_object(name)
        except DomainRequestError as exc:
            return {'status': exc.status, **exc.data}
    assert op == "read"
    names = [row["virtual_path"] for row in (await domain.list_objects())["objects"]]
    try:
        meta = await domain.get_object(name)
    except DomainRequestError as exc:
        return {"names": names, "status": exc.status, "error": exc.data["error"]}
    with open("vfs://" + name, "rb") as stream:
        return {"names": names, "owner": meta["owner"], "path": meta["virtual_path"],
                "content": stream.read().decode("ascii")}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
