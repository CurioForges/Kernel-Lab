"""Submit simultaneous local storage operations using the public Python SDK."""
import asyncio
import sys
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": "Lab concurrent storage witness", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


def value(version):
    return {"owner": role, "version": version, "mirror": [role, version], "nested": {"marker": version}}


@domain.handler("exercise", contract("Exercise"))
async def exercise(msg):
    count = msg.data["count"]
    await domain.storage_insert("shared", "race", {"owner": role})
    await domain.storage_insert("replace", "race", value(-1))

    async def patch(i):
        return await domain.storage_update("shared", {f"k{i:02d}": i})

    async def independent(i):
        return await domain.storage_insert(f"record-{i:02d}", "race", value(i))

    async def replace(i):
        return await domain.storage_update("replace", value(i), patch=False)

    async def peek():
        data = await domain.storage_query(record_id="replace")
        return data["items"][0]["data"]

    tasks = []
    for i in range(count):
        tasks.extend([patch(i), independent(i), replace(i), peek()])
    gathered = await asyncio.gather(*tasks)
    shared = (await domain.storage_query(record_id="shared"))["items"][0]["data"]
    final = (await domain.storage_query(record_id="replace"))["items"][0]["data"]
    return {"receipts": len(gathered), "observed_readbacks": gathered[3::4], "patched": shared, "replaced": final}


asyncio.run(domain.run_async())
