"""Synthetic producer, ordinary handler and four public SDK stream subscriptions."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
PREFIX = "lab-four-streams-"
STREAMS = ("logs", "notify", "telemetry", "observer")
KINDS = ("LogEvent", "NotifyEvent", "TelemetryEvent", "ObservationEvent")


def contract(*kinds):
    return {"purpose": "Lab stream separation", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}
        for kind in kinds]}


if role in {"early", "late"}:
    def record(kind, row):
        if kind == "logs":
            value = row.get("message", "")
        elif kind == "notify":
            value = row.get("message", "")
        elif kind == "telemetry":
            value = row.get("marker", "")
        elif row.get("target") == "worker.probe":
            if row.get("status") != "completed":
                return
            value = (row.get("details") or {}).get("marker", "")
        else:
            return
        if value.startswith(PREFIX):
            with Path(f"streams-{role}.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps({"stream": kind, "label": value.removeprefix(PREFIX)}) + "\n")

    def wire_callbacks():
        domain.on_log(lambda row: record("logs", row))
        domain.on_notify(lambda row: record("notify", row))
        domain.on_telemetry(lambda row: record("telemetry", row))
        domain.on_observation(lambda row: record("observer", row))

    @domain.on_receipt
    def receipts(row):
        with Path(f"receipts-{role}.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"target": row.get("target"), "status": row.get("status"),
                                  "message_id": row.get("message_id")}) + "\n")

    async def toggle(enable, kind=None):
        actions = STREAMS if kind is None else (kind,)
        assert all(action in STREAMS for action in actions)
        key = "subscribe_" if enable else "unsubscribe_"
        return [await getattr(domain, key + action)() for action in actions]

    @domain.handler("toggle", contract("Toggle"))
    async def change(msg):
        return {"receipts": await toggle(msg.data["enabled"], msg.data.get("stream"))}

    async def start():
        if role == "early":
            wire_callbacks()
        await toggle(True)
        if role == "late":
            wire_callbacks()
        Path(f"subscribed-{role}").touch(exist_ok=False)

elif role == "worker":
    @domain.handler("probe", contract(*KINDS))
    async def probe(msg):
        with Path("same-name-executions.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"id": msg.message_id, "type": msg.message_type, "marker": msg.data["marker"]}) + "\n")
        return {"marker": msg.data["marker"], "kind": msg.message_type}

    async def start():
        pass

else:
    @domain.handler("fire", contract("Fire"))
    async def fire(msg):
        label = msg.data["label"]
        marker = PREFIX + label
        domain.logger.info(marker)
        await domain.notify("info", marker, "LabSubscriptionNotice")
        await domain.request("kernel.telemetry", "LabSubscriptionMetric", {}, {"marker": marker})
        business = []
        for kind in KINDS:
            detailed = marker + "-" + kind
            reply = await domain.request("worker.probe", kind, {}, {"marker": detailed})
            history = await domain.query_observer(message_id=reply["message_id"], limit=10)
            business.append({"id": reply["message_id"], "data": reply["data"],
                             "stages": [e["status"] for e in history["events"]]})
        return {"business": business}

    async def start():
        pass


asyncio.run(domain.run_async(on_start=start))
