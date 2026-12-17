"""Record public SDK request intervals for ordinary replacement/read overlap."""
import asyncio
import json
import sys
import time
from pathlib import Path

from atelier_sdk import AtelierDomain

role, trace = sys.argv[1:]
domain = AtelierDomain(role)
contract = {"purpose": "Check complete storage values during overlapping client requests",
            "version": 1, "messages": [{"message_type": "ReadWindow", "params_schema": {"const": {}},
            "data_schema": {"const": {}}, "result_schema": {"type": "object"},
            "example": {"params": {}, "data": {}, "result": {}}}]}


def value(i):
    return {"revision": i, "nested": {"inverse": -i}, "body": [str(i), f"row-{i}"]}


@domain.handler("window", contract)
async def window(_):
    origin = time.monotonic_ns()

    async def operation(phase, kind, params, data=None, version=None):
        start = time.monotonic_ns() - origin
        result = await domain.request("kernel.storage", kind, params, data or {}, timeout=10)
        return {"phase": phase, "start_ns": start, "end_ns": time.monotonic_ns() - origin,
                "version": version, "receipt": result}

    target = {"record_id": "observed"}
    seeded = await operation("seed", "StorageInsert", {**target, "category": "proof"}, value(-1), -1)
    before = await operation("before", "StorageQuery", target)
    work = []
    for i in range(24):
        for j in (2 * i, 2 * i + 1):
            work.append(operation("write", "StorageUpdate", {**target, "patch": False}, value(j), j))
        work.append(operation("sample", "StorageQuery", target))
    mixed = await asyncio.gather(*work)
    after = await operation("after", "StorageQuery", target)
    rows = [seeded, before, *mixed, after]
    Path(trace).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return {"operations": len(rows),
            "message_ids": [r["receipt"]["message_id"] for r in rows]}


asyncio.run(domain.run_async())
