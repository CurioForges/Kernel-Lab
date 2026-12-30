"""Two ordinary test workers with a bounded, local test-only rendezvous."""
import asyncio
import json
import sys
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
ds = {"type": "object", "required": ["id", "mode"], "additionalProperties": False,
      "properties": {"id": {"type": "string"}, "mode": {"enum": ["echo", "gate"]}}}
rs = {"type": "object", "required": ["id", "role", "generation"],
      "properties": {k: {"type": "string"} for k in ("id", "role", "generation")}}

@domain.handler("echo", {"purpose": "Ordinary bounded test work", "version": 1, "messages": [{
    "message_type": "Echo", "params_schema": {"const": {}}, "data_schema": ds,
    "result_schema": rs, "example": {"params": {}, "data": {"id": "sample", "mode": "echo"},
                                    "result": {"id": "sample", "role": role, "generation": "fixed"}}}]})
async def echo(msg):
    ident = msg.data["id"]
    entered = time.monotonic_ns()
    if msg.data["mode"] == "gate":
        # Fixed safe fixture IDs; no external file input or path traversal.
        assert ident in {"pair0-worker0", "pair0-worker1", "pair1-worker0", "pair1-worker1"}
        Path(ident + ".entered").write_text(json.dumps({"id": ident, "message_id": msg.message_id,
                                                        "entered_ns": entered}), encoding="utf-8")
        end = time.monotonic() + 10
        gate = Path(ident.split("-")[0] + ".release")
        while not gate.exists():
            if time.monotonic() > end:
                raise RuntimeError("ordinary test rendezvous timed out")
            await asyncio.sleep(.02)
    row = {"id": ident, "role": role, "message_id": msg.message_id, "entered_ns": entered,
           "finished_ns": time.monotonic_ns()}
    with Path(role + "-executions.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return {"id": ident, "role": role, "generation": "fixed"}

asyncio.run(domain.run_async())
