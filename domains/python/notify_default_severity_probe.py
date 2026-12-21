"""Ordinary SDK Notify fixture: exact payload and an omitted severity."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, folder = sys.argv[1:]
root = Path(folder)
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": "Notify severity fixture", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


if role == "listener":
    def receive(row):
        with (root / "default-notify-callbacks.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")

    domain.on_notify(receive)

    @domain.handler("health", contract("Health"))
    async def health(_msg):
        return {"ready": True}

    async def start():
        await domain.subscribe_notify()
        (root / "default-notify-ready").touch()

else:
    @domain.handler("fire", contract("Fire"))
    async def fire(msg):
        params = {"channel": "lab"}
        if msg.data["explicit"]:
            params["severity"] = "warning"
        body = {"message": "lab-default-severity", "detail": [0, False, None, "\u96ea"]}
        request = {"params": params, "data": body}
        with (root / "default-notify-requests.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(request) + "\n")
        return (await domain.request("kernel.notify", "LabNotice", params, body, timeout=8))["data"]

    async def start():
        pass

asyncio.run(domain.run_async(on_start=start))
