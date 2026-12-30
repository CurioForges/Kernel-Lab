"""Observe ordinary asynchronous Notify callback task lifetime, using public APIs."""
import asyncio
import json
import os
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
prefix = "lab-async-cleanup-"

def contract(kind):
    return {"purpose": "Notify callback task lifetime", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}
    ]}

def append(stage, row):
    item = {"stage": stage, "message": row["message"], "pid": os.getpid()}
    with Path(role + "-callbacks.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps(item) + "\n")

def relevant(row):
    return row.get("message", "").startswith(prefix)

if role == "publisher":
    @domain.handler("fire", contract("Fire"))
    async def fire(msg):
        return (await domain.request("kernel.notify", "LabAsyncCleanup", {"channel": "lab"},
                                     {"message": prefix + msg.data["label"]}))["data"]
    async def start():
        pass
else:
    async def subject_callback(row):
        if not relevant(row):
            return
        append("entered", row)
        label = row["message"].removeprefix(prefix)
        if label.startswith("held-"):
            for _ in range(1200):
                if Path("release-" + label).is_file():
                    break
                await asyncio.sleep(.01)
            else:
                raise TimeoutError("callback input gate expired")
        append("finished", row)

    def peer_callback(row):
        if relevant(row):
            append("entered", row)
            append("finished", row)

    domain.on_notify(subject_callback if role == "subject" else peer_callback)

    @domain.handler("state", contract("State"))
    async def state(msg):
        action = msg.data.get("action", "sample")
        reply = None
        if action == "off":
            reply = await domain.unsubscribe_notify()
        elif action == "on":
            reply = await domain.subscribe_notify()
        elif action != "sample":
            raise ValueError(action)
        tasks = [t for t in asyncio.all_tasks() if
                 t.get_coro().__qualname__ == subject_callback.__qualname__ and not t.done()]
        return {"pid": os.getpid(), "task_ids": sorted(id(t) for t in tasks), "reply": reply}

    async def start():
        await domain.subscribe_notify()
        Path(role + "-subscribed").touch(exist_ok=False)

asyncio.run(domain.run_async(on_start=start))
