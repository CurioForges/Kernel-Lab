"""Synthetic logs and public runtime health for a disposable domain."""
import asyncio
from atelier_sdk import AtelierDomain

domain = AtelierDomain("fullprobe")

def contract(kind):
    return {"purpose": "Test log journal health", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}
    }]}

@domain.handler("emit", contract("Emit"))
async def emit(msg):
    phase = msg.data["phase"]
    assert phase in {"baseline", "full", "recovered"}
    domain.logger.info("lab-spool-volume-" + phase + (":" + "x" * (256 * 1024) if phase == "full" else ""))
    return {"phase": phase}

@domain.handler("health", contract("Health"))
async def health(_msg):
    result = await domain.request("kernel.runtime", "QueryRuntime", {}, {})
    return {"logging": result["data"]["logging"]}

asyncio.run(domain.run_async())
