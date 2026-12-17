"""Exercise actual omission versus explicit JSON null through the public Python SDK."""
import asyncio
from atelier_sdk import AtelierDomain

domain = AtelierDomain("payloadmodel")
contract = {
    "purpose": "Compare three ordinary storage payload inputs",
    "version": 1,
    "messages": [{"message_type": "ComparePayloads", "params_schema": {"const": {}},
                  "data_schema": {"const": {}}, "result_schema": {"type": "object"},
                  "example": {"params": {}, "data": {}, "result": {"writes": {}, "reads": {}}}}],
}


@domain.handler("compare", contract)
async def compare(_message):
    keys = ("explicit-null", "omitted", "object")
    def params(key):
        return {"record_id": key, "category": "payload-proof"}

    explicit = await domain.request("kernel.storage", "StorageInsert", params(keys[0]), None, timeout=10)
    omitted = await domain.request("kernel.storage", "StorageInsert", params(keys[1]), timeout=10)
    obj = await domain.request("kernel.storage", "StorageInsert", params(keys[2]),
                               {"nested": {"present": None}, "n": 7}, timeout=10)
    reads = {}
    for key in (*keys, "absent-record"):
        reads[key] = await domain.request("kernel.storage", "StorageQuery", params(key), timeout=10)
    return {"writes": dict(zip(keys, (explicit, omitted, obj))), "reads": reads}


asyncio.run(domain.run_async())
