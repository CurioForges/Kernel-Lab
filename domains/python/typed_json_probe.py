"""Echo ordinary contract-admitted JSON values and record true handler entries."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

name, directory = sys.argv[1:3]
root = Path(directory)
domain = AtelierDomain(name)
schema = {"type": ["object", "integer", "null", "string"]}

@domain.handler("echo", {"purpose": "Echo an admitted JSON value", "version": 1, "messages": [{
    "message_type": "Echo", "params_schema": {"const": {}}, "data_schema": schema,
    "result_schema": schema, "example": {"params": {}, "data": 7, "result": 7},
}]})
async def echo(msg):
    with (root / "typed.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"id": msg.message_id, "value": msg.data}) + "\n")
    return msg.data

asyncio.run(domain.run_async())
