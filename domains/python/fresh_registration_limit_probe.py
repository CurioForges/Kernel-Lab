"""Fresh-domain registration with one ordinary declaration above the published count limit."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

role, folder = sys.argv[1:]
root = Path(folder)
domain = AtelierDomain(role)
batch = []
for i in range(129):
    name = f"slot{i:03d}"
    spec = {"purpose": "Ordinary inventory slot", "version": 1, "messages": [
        {"message_type": "Probe", "params_schema": {"const": {}}, "data_schema": {"const": {}},
         "result_schema": {"const": {}}, "example": {"params": {}, "data": {}, "result": {}}}]}
    batch.append({"name": name, **spec})
    @domain.handler(name, spec)
    async def probe(msg):
        with (root / "unexpected-slot-entry.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"message_id": msg.message_id}) + "\n")
        return {}

(root / "declared-batch.json").write_text(json.dumps(batch), encoding="utf-8")

async def start():
    (root / "unexpected-ready").touch()

try:
    asyncio.run(domain.run_async(on_start=start))
except DomainRequestError as exc:
    (root / "register-refusal.json").write_text(json.dumps({
        "status": exc.status, "data": exc.data, "message_id": exc.message_id}), encoding="utf-8")
    raise
