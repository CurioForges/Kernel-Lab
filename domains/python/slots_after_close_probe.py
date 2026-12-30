"""Observe public Python SDK result-slot counters after its normal run loop ends."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

role = sys.argv[1]
sdk = AtelierDomain(role)
stages = {}
stop_task = None
schema = {"type": "object"}

def save(name, data):
    p = Path(name)
    temp = p.with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(p)

async def until(test):
    for _ in range(1200):
        if test():
            return
        await asyncio.sleep(.01)
    raise TimeoutError("missing bounded fixture checkpoint")

def handler(name, kind):
    return sdk.handler(name, {"purpose": "Owned result-slot lifecycle fixture", "version": 1,
                             "messages": [{"message_type": kind, "params_schema": {"const": {}},
                                           "data_schema": schema, "result_schema": schema,
                                           "example": {"params": {}, "data": {}, "result": {}}}]})

if role == "target":
    @handler("work", "Work")
    async def work(msg):
        k = msg.data["kind"]
        entry = {"id": msg.message_id, "kind": k}
        if k == "held":
            save("held-entry.json", entry)
            await until(Path("release-held").exists)
        with Path("effects.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
        return {"kind": k, "done": True}
    asyncio.run(sdk.run_async())
else:
    @sdk.on_receipt
    def receive(row):
        if row.get("target") == "target.work":
            stages.setdefault(row["message_id"], []).append(row["status"])

    @handler("prepare", "Prepare")
    async def prepare(_msg):
        before = sdk.stats()
        assert before["results"] == before["pending"] == 0
        completed = await sdk.send("target.work", "Work", data={"kind": "first"})
        await until(lambda: stages.get(completed, []) == ["sent", "received", "started", "completed"])
        held = await sdk.send("target.work", "Work", data={"kind": "held"})
        await until(lambda: stages.get(held, []) == ["sent", "received", "started"])
        during = sdk.stats()
        assert during["results"] == 2 and during["pending"] == 0
        save("slots-before-close.json", {"before": before, "during": during,
                                         "completed": completed, "held": held, "stages": stages})
        return {"completed": completed, "held": held}

    async def stop_when_requested():
        await until(Path("request-close").exists)
        sdk.shutdown()

    def start():
        global stop_task
        stop_task = asyncio.create_task(stop_when_requested())

    async def close():
        save("on-close-stats.json", sdk.stats())
        # Wait for the SDK's own reader-loop closure, which may be awakened by
        # the legitimate held request's final receipt. Never edit transport internals.
        await until(lambda: sdk.stats()["transport_closed"])
        await until(lambda: sdk.stats()["results"] == 0 and sdk.stats()["pending"] == 0)

    async def main():
        await sdk.run_async(on_start=start, on_close=close)
        save("after-close-stats.json", sdk.stats())
    asyncio.run(main())
