"""Hold one ordinary Python VFS writer open until the fixture exits."""
import asyncio
import os
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
held = None
payload = b"flushed-but-not-closed" * 128


def contract(message):
    return {"purpose": "Check the C4 flush/close publication boundary", "version": 1, "messages": [{
        "message_type": message, "params_schema": {"const": {}}, "data_schema": {"const": {}},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


@domain.handler("stage", contract("StageC4"))
async def stage(_):
    global held
    assert role == "stager" and held is None
    with open("vfs://committed.bin", "wb") as control:
        control.write(b"closed-control")
    held = open("vfs://pending.bin", "wb")
    assert held.write(payload) == len(payload)
    held.flush()
    assert not held.closed
    return {"flushed_bytes": len(payload), "writer_open": True, "pid": os.getpid()}


@domain.handler("fixture_exit", contract("ExitC4Fixture"))
async def fixture_exit(_):
    assert role == "stager" and held is not None and not held.closed
    os._exit(23)  # This fixture exits itself without running Python writer finalizers.


@domain.handler("observe", contract("ObserveC4"))
async def observe(_):
    assert role == "observer"
    try:
        item = await domain.get_object("pending.bin", owner="stager")
    except DomainRequestError as exc:
        pending = {"status": exc.status, "error": exc.data["error"]}
    else:
        pending = {"status": "completed", "size": item["size"]}
    items = (await domain.list_objects(owner="stager"))["objects"]
    control = await domain.get_object("committed.bin", owner="stager")
    return {"pending": pending, "listed": sorted(x["virtual_path"] for x in items),
            "control": [control["owner"], control["virtual_path"], control["size"]], "pid": os.getpid()}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
