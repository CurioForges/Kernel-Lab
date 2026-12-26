"""Observe an actual normal-close known-ID waiter without attributing loop cancellation to the SDK."""
import asyncio
import json
import time
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

sdk = AtelierDomain("source")
stages = []
tasks = {}
root = Path.cwd()


def save(name, row):
    path = root / (name + ".json")
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(row), encoding="utf-8")
    temp.replace(path)


async def until(condition):
    deadline = time.monotonic() + 15
    while not condition():
        if time.monotonic() >= deadline:
            raise TimeoutError("owned fixture gate")
        await asyncio.sleep(.01)


@sdk.on_receipt
def receipt(r):
    if r.get("target") == "target.finish":
        stages.append({k: r.get(k) for k in ("message_id", "status", "data")})


async def actual_wait(mid):
    save("wait-entry", {"id": mid, "ns": time.monotonic_ns(), "stats": sdk.stats()})
    try:
        value = await sdk.wait_result(mid, timeout=None)
        save("wait-ended", {"kind": "result", "receipt": value, "ns": time.monotonic_ns()})
    except DomainRequestError as e:
        save("wait-ended", {"kind": "sdk_error", "status": e.status, "data": e.data,
                            "id": e.message_id, "ns": time.monotonic_ns()})
    except asyncio.CancelledError:
        save("wait-ended", {"kind": "loop_cancelled", "id": mid, "ns": time.monotonic_ns()})
        raise


@sdk.handler("submit", {"purpose": "Observe ordinary SDK close", "version": 1, "messages": [
    {"message_type": "Submit", "params_schema": {"const": {}}, "data_schema": {"const": {}},
     "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]})
async def submit(_):
    mid = await sdk.send("target.finish", "Finish", {}, {})
    await until(lambda: [x["status"] for x in stages] == ["sent", "received", "started"])
    tasks["wait"] = asyncio.create_task(actual_wait(mid))
    await until(lambda: (root / "wait-entry.json").exists())
    assert not tasks["wait"].done()
    return {"id": mid}


async def stop_at_gate():
    await until(lambda: (root / "go-close").exists())
    save("close-request", {"ns": time.monotonic_ns(), "stages": stages, "stats": sdk.stats()})
    sdk.shutdown()


async def on_start():
    tasks["stop"] = asyncio.create_task(stop_at_gate())


async def on_close():
    save("close-callback", {"ns": time.monotonic_ns(), "stats": sdk.stats()})


async def main():
    await sdk.run_async(on_start=on_start, on_close=on_close)
    save("run-return", {"ns": time.monotonic_ns(), "stats": sdk.stats()})
    # Do not cancel the waiter or close the loop while assessing actual SDK behavior.
    # A short declared observation interval is distinct from a public timing SLA.
    end = time.monotonic() + 2
    while not tasks["wait"].done() and time.monotonic() < end:
        await asyncio.sleep(.01)
    save("before-loop-exit", {"ns": time.monotonic_ns(), "done": tasks["wait"].done(),
                              "stages": stages, "stats": sdk.stats()})


asyncio.run(main())
