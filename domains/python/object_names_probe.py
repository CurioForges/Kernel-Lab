"""Create a few ordinary C4 names using the public Python SDK."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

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


@domain.handler("inspect", {"purpose": "Read an existing fixture object by name", "version": 1, "messages": [{
    "message_type": "ObjectInspect", "params_schema": {"const": {}},
    "data_schema": {"enum": [{"name": name} for name in FILES]},
    "result_schema": SHAPE, "example": {"params": {}, "data": {"name": "plain.bin"}, "result": {}},
}]})
async def inspect(msg):
    name = msg.data["name"]
    try:
        item = await domain.get_object(name)
    except DomainRequestError as exc:
        outcome = {"status": exc.status, "error": exc.data["error"]}
    else:
        with open("vfs://" + name, "rb") as file:
            outcome = {"status": "completed", "owner": item["owner"], "path": item["virtual_path"],
                       "size": item["size"], "sha256": hashlib.sha256(file.read()).hexdigest()}
    outcome["listed"] = sorted(r["virtual_path"] for r in (await domain.list_objects())["objects"])
    return outcome



@domain.handler("replace", {"purpose": "Replace one ordinary C4 object with controlled bytes",
                            "version": 1, "messages": [{
    "message_type": "ObjectReplace", "params_schema": {"const": {}},
    "data_schema": {"enum": [{"text": t} for t in ("alpha", "beta-replacement", "z")]},
    "result_schema": SHAPE, "example": {"params": {}, "data": {"text": "alpha"}, "result": {}},
}]})
async def replace(msg):
    name = "plain.bin"
    with open("vfs://" + name, "wb") as file:
        file.write(msg.data["text"].encode("ascii"))
    item = await domain.get_object(name)
    with open("vfs://" + name, "rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()
    return {"path": item["virtual_path"], "size": item["size"], "sha256": digest}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
