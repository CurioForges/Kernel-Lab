"""Bounded subprocess output from an isolated SDK domain."""
import asyncio
import json
from pathlib import Path
import sys
import time

from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("noisylogger")
PREFIX = "lab-noisy-business-"


@domain.handler("emit", {"purpose": "Emit ordinary diagnostics until the test releases the gate", "version": 1,
    "messages": [{"message_type": "Emit", "params_schema": {"const": {}},
                  "data_schema": {"const": {}}, "result_schema": {"type": "object"},
                  "example": {"params": {}, "data": {}, "result": {"pairs": 1}}}]})
async def emit(_):
    deadline = time.monotonic() + 20
    for seq in range(4096):
        at = time.time_ns()
        for stream, name in ((sys.stdout, "out"), (sys.stderr, "err")):
            print(json.dumps({"marker": PREFIX + name, "sequence": seq, "at_ns": at}), file=stream, flush=True)
        if seq == 0:
            (root / "noise-started").touch()
        if (root / "noise-release").is_file():
            return {"pairs": seq + 1}
        if time.monotonic() >= deadline:
            break
        await asyncio.sleep(.003)
    raise RuntimeError("noise fixture release deadline exceeded")


asyncio.run(domain.run_async())
