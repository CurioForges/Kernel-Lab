"""Use independent SDK domains so update and restart reach the supervisor concurrently."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
operations = {"updater": ("UpdateDomain", "worker"), "restarter": ("RestartDomain", "worker"),
              "other": ("StopDomain", "worker0")}


@domain.handler("go", {"purpose": "Concurrent lifecycle operation witness", "version": 1, "messages": [{
    "message_type": "Go", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def go(msg):
    kind, target = operations[role]
    params = {"domain": target}
    if role == "updater":
        params["spec"] = msg.data["spec"]
    ident = await domain.send("kernel.supervisor", kind, params, {}, timeout=10)
    Path(role + "-accepted.json").write_text(json.dumps({"message_id": ident, "method": kind}), encoding="utf-8")
    result = await domain.wait_result(ident, timeout=15)
    return {"id": ident, "result": result["data"]}


asyncio.run(domain.run_async())
