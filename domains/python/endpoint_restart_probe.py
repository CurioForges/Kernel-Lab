"""Attest only opaque identities from regular SDK-managed endpoint assignments."""
import asyncio
import hashlib
import os
from pathlib import Path
import sys

from atelier_sdk import AtelierDomain

role, generation = sys.argv[1:3]
key = (Path.cwd() / "endpoint-label-key").read_bytes()
assigned = [os.environ.get(name) for name in ("ATELIER_IPC_IN", "ATELIER_IPC_OUT")]
if not all(assigned):
    raise RuntimeError("normal SDK endpoints were not assigned")
labels = [hashlib.blake2b(value.encode(), key=key, digest_size=16).hexdigest()
          for value in assigned]
if sys.argv[3:] == ["--inspect-endpoint-lifetime"]:
    import json
    path = Path.cwd() / f"endpoint-private-{os.getpid()}.json"
    path.write_text(json.dumps(assigned), encoding="utf-8")
del key, assigned
domain = AtelierDomain(role)
obj = {"type": "object"}

@domain.handler("sample", {"purpose": "Attest opaque fixture endpoint labels", "version": 1,
    "messages": [{"message_type": "Sample", "params_schema": {"const": {}},
    "data_schema": obj, "result_schema": obj,
    "example": {"params": {}, "data": {}, "result": {"generation": "initial",
    "pid": 1, "labels": ["ingress-label", "egress-label"]}}}]})
async def sample(_msg):
    return {"generation": generation, "pid": os.getpid(), "labels": labels}

asyncio.run(domain.run_async())
