"""Emit identical ordinary log text from independently registered SDK domains."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

role, folder = sys.argv[1:]
domain = AtelierDomain(role)
prefix = "lab-mode-check-shared-"

@domain.handler("emit", {"purpose": "Emit ordinary logs", "version": 1, "messages": [{
    "message_type": "Emit", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}
}]})
async def emit(msg):
    domain.logger.info(prefix + "structured")
    print(prefix + "stdout", flush=True)
    print(prefix + "stderr", file=sys.stderr, flush=True)
    (Path(folder) / (role + "-origin.json")).write_text(
        json.dumps({"domain": role, "message_id": msg.message_id}), encoding="utf-8")
    return {"domain": role}

asyncio.run(domain.run_async())
