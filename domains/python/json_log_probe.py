"""Write ordinary JSON application diagnostics to both process streams."""
import asyncio
import json
import sys

from atelier_sdk import AtelierDomain

domain = AtelierDomain("jsonlogger")


@domain.handler("emit", {"purpose": "Emit structured application diagnostics", "version": 1,
    "messages": [{"message_type": "Emit", "params_schema": {"const": {}},
    "data_schema": {"const": {}}, "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {}, "result": {"lines": 24}}}]})
async def emit(_):
    for channel, stream in (("out", sys.stdout), ("err", sys.stderr)):
        for sample in range(12):
            print(json.dumps({"marker": f"lab-json-diag-{channel}-{sample:02}", "sample": sample}),
                  file=stream, flush=True)
    return {"lines": 24}


asyncio.run(domain.run_async())
