"""Observe only the named synthetic value, never the process environment."""
import asyncio
import json
import os
from pathlib import Path
import sys

from atelier_sdk import AtelierDomain

name, folder, key = sys.argv[1:4]
domain = AtelierDomain(name)
schema = {"type": "object", "required": ["tag"], "additionalProperties": False,
          "properties": {"tag": {"type": "string"}}}
out = {"type": "object"}


@domain.handler("inspect", {"purpose": "Observe one synthetic fixture value", "version": 1,
    "messages": [{"message_type": "Inspect", "params_schema": {"const": {}}, "data_schema": schema,
                  "result_schema": out, "example": {"params": {}, "data": {"tag": "sample"},
                                                     "result": {"value": "sample"}}}]})
async def inspect(msg):
    row = {"name": name, "pid": os.getpid(), "tag": msg.data["tag"],
           "value": os.environ.get(key), "message_id": msg.message_id}
    with (Path(folder) / (name + ".jsonl")).open("a", encoding="utf-8") as witness:
        witness.write(json.dumps(row) + "\n")
    return row


if __name__ == "__main__":
    asyncio.run(domain.run_async())
