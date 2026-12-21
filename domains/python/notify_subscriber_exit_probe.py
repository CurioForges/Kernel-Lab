"""Two normal Notify subscribers; only the subject voluntarily exits the SDK."""
import asyncio
import json
import os
from pathlib import Path
import sys
import time

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": "Observe normal Notify subscriber exit", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}},
        "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
        "example": {"params": {}, "data": {}, "result": {}},
    }]}


def save(name, data):
    pending = Path(name + ".tmp")
    pending.write_text(json.dumps(data), encoding="utf-8")
    pending.replace(name)


async def stop_at_gate():
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if Path("subject-exit").exists():
            domain.shutdown()
            return
        await asyncio.sleep(.025)
    domain.shutdown()


gate_task = None
if role == "publisher":
    @domain.handler("fire", contract("Fire"))
    async def fire(msg):
        phase = msg.data["phase"]
        return (await domain.request("kernel.notify", "LabSdkExitNotice", {"channel": "lab"},
                                     {"message": "lab-sdk-exit-" + phase}, timeout=8))["data"]

    async def start():
        pass
else:
    def receive(row):
        with Path(f"{role}-callbacks.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")

    domain.on_notify(receive)

    @domain.handler("health", contract("Health"))
    async def health(_msg):
        return {"pid": os.getpid()}

    async def start():
        global gate_task
        await domain.subscribe_notify()
        save(role + "-subscribed.json", {"pid": os.getpid()})
        if role == "subject":
            gate_task = asyncio.create_task(stop_at_gate())

asyncio.run(domain.run_async(on_start=start))
if role == "subject":
    assert Path("subject-exit").is_file(), "SDK shutdown gate expired"
    save("subject-sdk-returned.json", {"pid": os.getpid(), "normal": True})
