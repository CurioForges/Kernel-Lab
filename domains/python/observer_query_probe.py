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


asyncio.run(domain.run_async())
