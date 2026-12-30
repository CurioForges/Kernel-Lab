"""Normal SDK shutdown, with target-side records outside the SDK."""
import asyncio
import json
from pathlib import Path
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)


@domain.handler("echo", {"purpose": "Lab shutdown control", "version": 1, "messages": [{
    "message_type": "EchoShutdown", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def echo(msg):
    with Path("shutdown-target.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"id": msg.message_id, "token": msg.data["token"]}) + "\n")
    return msg.data


def publish(path, data):
    pending = Path(path + ".tmp")
    pending.write_text(json.dumps(data), encoding="utf-8")
    pending.replace(path)


async def stop_at_gate():
    for _ in range(1000):
        if Path("normal-shutdown").exists():
            domain.shutdown()
            return
        await asyncio.sleep(0.02)
    domain.shutdown()


gate_task = None


async def start():
    if role == "subject":
        result = await domain.request("target.echo", "EchoShutdown", data={"token": "before"}, timeout=5)
        publish("before.json", result)
        global gate_task
        gate_task = asyncio.create_task(stop_at_gate())


async def close():
    if role != "subject":
        return
    assert Path("normal-shutdown").is_file(), "shutdown gate expired"
    before = domain.stats()
    attempts = []
    for method in ("send", "request"):
        try:
            await asyncio.wait_for(
                getattr(domain, method)("target.echo", "EchoShutdown", data={"token": "closed-" + method}),
                1.0,
            )
        except DomainRequestError as err:
            attempts.append({"method": method, "status": err.status, "data": err.data})
    publish("after.json", {"attempts": attempts, "before": before, "after": domain.stats()})


asyncio.run(domain.run_async(on_start=start, on_close=close))
