"""Ordinary document-local JSON Schema references in public SDK registration."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

name, root = sys.argv[1:3]
root = Path(root)
domain = AtelierDomain(name)
plan = json.loads((root / "variants.json").read_text(encoding="utf-8"))
for variant, schema in plan.items():
    contract = {"purpose": f"Local reference fixture {variant}", "version": 1, "messages": [{
        "message_type": "Count", "params_schema": {"const": {}}, "data_schema": schema,
        "result_schema": {"type": "integer"}, "example": {"params": {}, "data": 7, "result": 7},
    }]}

    def install(handler, spec):
        @domain.handler(handler, spec)
        async def count(msg):
            with (root / "entered.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps({"id": msg.message_id, "variant": handler, "value": msg.data}) + "\n")
            return msg.data

    install(variant, contract)

asyncio.run(domain.run_async())
