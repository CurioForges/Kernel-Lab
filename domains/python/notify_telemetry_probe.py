"""Public SDK producers and subscribers for isolated notification and telemetry tests."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, folder = sys.argv[1:]
root = Path(folder)
domain = AtelierDomain(role)

CASES = {
    "rich": ("kernel.notify", "LabAlert", {"severity": "warning", "channel": "lab"},
             {"message": "lab-system-rich", "detail": {"ok": False, "values": [1, None, "汉字"]}}),
    "default": ("kernel.notify", "LabInfo", {"level": "info"},
                {"text": "lab-system-default", "message": "unused-fallback"}),
    "unobserved": ("kernel.notify", "LabDetached", {"severity": "error"}, {"message": "lab-system-detached"}),
    "object": ("kernel.telemetry", "LabGauge", {"unit": "items"}, {"value": 42, "tags": ["lab"]}),
    "primitive": ("kernel.telemetry", "LabPrimitive", {"unit": "count"}, 9),
    "control": ("kernel.telemetry", "SubscribeTelemetry", {}, {}),
    "control_undo": ("kernel.telemetry", "UnsubscribeTelemetry", {}, {}),
}


def contract(kind):
    return {"purpose": "Lab system streams test", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


if role == "listener":
    def record(kind, row):
        with (root / "system-events.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"stream": kind, "event": row}) + "\n")

    domain.on_notify(lambda row: record("notify", row))
    domain.on_telemetry(lambda row: record("telemetry", row))

    @domain.handler("health", contract("Health"))
    async def health(_msg):
        return {"ready": True}

    async def start():
        await domain.subscribe_notify()
        await domain.subscribe_telemetry()
        marker = root / "subscriptions.count"
        marker.write_text(str(int(marker.read_text()) + 1 if marker.exists() else 1))

else:
    @domain.handler("fire", contract("Fire"))
    async def fire(msg):
        target, kind, params, data = CASES[msg.data["case"]]
        return (await domain.request(target, kind, params, data, timeout=8))["data"]

    async def start():
        pass


asyncio.run(domain.run_async(on_start=start))
