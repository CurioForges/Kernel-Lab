"""Capture system callbacks and business receipts on one SDK connection."""
import asyncio
import json
from pathlib import Path

from atelier_sdk import AtelierDomain

domain = AtelierDomain("watch")
path = Path("watch-trace.jsonl")
PREFIX = "lab-four-streams-"


def record(kind, row):
    with path.open("a", encoding="utf8") as handle:
        handle.write(json.dumps({"kind": kind, "row": row}) + "\n")


@domain.on_receipt
def on_receipt(row):
    record("receipt", row)


@domain.on_log
def on_log(row):
    if row.get("message", "").startswith(PREFIX):
        record("logs", row)


@domain.on_notify
def on_notify(row):
    if row.get("message", "").startswith(PREFIX):
        record("notify", row)


@domain.on_telemetry
def on_telemetry(row):
    if row.get("marker", "").startswith(PREFIX):
        record("telemetry", row)


@domain.on_observation
def on_observation(row):
    if row.get("target") == "worker.probe" and row.get("status") == "completed":
        marker = (row.get("details") or {}).get("marker", "")
        if marker.startswith(PREFIX):
            record("observer", row)


@domain.handler("control", {"purpose": "Prove receipt watcher can receive genuine business replies",
                           "version": 1, "messages": [{
    "message_type": "Control", "params_schema": {"const": {}},
    "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {}, "result": {}},
}]})
async def control(msg):
    marker = msg.data["marker"]
    kind = msg.data["kind"]
    reply = await domain.request("worker.probe", kind, {}, {"marker": marker})
    return {"id": reply["message_id"], "payload": reply["data"]}


async def start():
    await domain.subscribe_logs()
    await domain.subscribe_notify()
    await domain.subscribe_telemetry()
    await domain.subscribe_observer()
    Path("watch-ready").touch(exist_ok=False)


asyncio.run(domain.run_async(on_start=start))
