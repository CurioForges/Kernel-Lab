"""Expose real Python SDK observer and runtime queries in a disposable domain."""
import asyncio
import json
import os
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("sampler")


@domain.handler("query", {"purpose": "Public observer and runtime query witness", "version": 1, "messages": [{
    "message_type": "Query", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def query(msg):
    params = msg.data.get("params", {})
    if msg.data.get("runtime"):
        result = await domain.request("kernel.runtime", "QueryRuntime", params, {})
    else:
        result = await domain.request("kernel.observer", "QueryObserver", params, {})
    label = msg.data["label"]
    if not label.replace("_", "").isalnum():
        raise ValueError("invalid fixture label")
    Path("query-" + label + ".json").write_text(json.dumps(result["data"]), encoding="utf-8")
    return {"id": result["message_id"], "pid": os.getpid()}


@domain.handler("measure", {"purpose": "Arm isolated SDK observer measurement", "version": 1, "messages": [{
    "message_type": "Measure", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def measure(_msg):
    # The fixture waits until the controller records its baseline, after this durable receipt.
    asyncio.create_task(measure_queries())
    return {"armed": True}


async def measure_queries():
    for phase, limit in (("control", 4), ("large", 1000)):
        for _ in range(400):
            if Path("query-measure-" + phase).exists():
                break
            await asyncio.sleep(.025)
        else:
            return
        records = []
        for i in range(4):
            reply = await domain.request("kernel.observer", "QueryObserver",
                                         {"source_domain": "driver", "limit": limit}, {})
            path = Path(f"query-measured-{phase}-{i}.json")
            path.write_text(json.dumps(reply["data"], ensure_ascii=False, separators=(",", ":")),
                            encoding="utf-8")
            records.append({"id": reply["message_id"], "name": path.name})
        done = Path("query-measure-" + phase + ".json")
        tmp = done.with_suffix(".tmp")
        tmp.write_text(json.dumps(records), encoding="utf-8")
        tmp.replace(done)


asyncio.run(domain.run_async())
