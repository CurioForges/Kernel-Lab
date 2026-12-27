"""Exercise local wait controls after an actual terminal SDK receipt."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("source")
trace = {}

@domain.on_receipt
def observed(row):
    if row.get("target") == "worker0.echo":
        trace.setdefault(row["message_id"], []).append(dict(row))

@domain.handler("drive", {"purpose":"Test local controls after terminal receipt", "version":1,"messages":[{
    "message_type":"Drive","params_schema":{"const":{}},"data_schema":{"const":{}},
    "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def drive(_msg):
    result = []
    for action in ("timeout", "cancel"):
        baseline = domain.stats()["results"]
        mid = await domain.send("worker0.echo","Echo",{},{"id":"terminal-"+action,"mode":"echo"},timeout=5)
        async with asyncio.timeout(5):
            while not trace.get(mid) or trace[mid][-1]["status"] != "completed":
                await asyncio.sleep(.005)
        assert [r["status"] for r in trace[mid]] == ["sent","received","started","completed"]
        assert domain.stats()["results"] == baseline+1
        terminal = trace[mid][-1]
        cancelled = False
        if action == "cancel":
            # Cancel only the newly-created wait task before its first step.
            # Actual remote terminal receipt has already been processed.
            task = asyncio.create_task(domain.wait_result(mid,timeout=5))
            assert task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                cancelled = True
            else:
                raise AssertionError("expected local cancellation")
            assert domain.stats()["results"] == baseline+1
        value = await domain.wait_result(mid,timeout=0 if action=="timeout" else 5)
        assert value == terminal and domain.stats()["results"] == baseline
        try:
            await domain.wait_result(mid,timeout=0)
        except DomainRequestError as error:
            assert error.status == "unknown_message" and error.message_id == mid
        else:
            raise AssertionError("consumed local slot should no longer exist")
        result.append({"action":action,"cancelled":cancelled,"terminal":terminal,
                       "value":value,"trace":trace[mid],"slots_before":baseline,
                       "slots_after":domain.stats()["results"]})
    return {"results":result}

asyncio.run(domain.run_async())
