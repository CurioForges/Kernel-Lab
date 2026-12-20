"""Send one standard Python VFS handle to the Node fixture."""
import asyncio

from atelier_sdk import AtelierDomain

domain = AtelierDomain("c4sender")


def contract(kind):
    return {"purpose": "Check the Python-to-Node file contract", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"const": {}},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]}


@domain.handler("prepare", contract("Prepare"))
async def prepare(_):
    with open("vfs://shared.bin", "wb") as out:
        out.write(bytes(range(256)) * 4096)
    obj = await domain.get_object("shared.bin")
    return {"owner": obj["owner"], "path": obj["virtual_path"], "size": obj["size"]}


@domain.handler("transfer", contract("Transfer"))
async def transfer(_):
    with open("vfs://shared.bin", "rb") as source:
        mid = await domain.send("c4receiver.receive", "Receive", {}, {"files": [{"ref": source}]}, timeout=15)
        reply = await domain.wait_result(mid, timeout=15)
    return {"sent_id": mid, "result": reply}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
