"""Read one normal nonpaged storage result, returning only a digest for the large read."""
import asyncio
import hashlib
import json

from atelier_sdk import AtelierDomain

domain = AtelierDomain("largequery")
contract = {
    "purpose": "Verify a bounded nonpaged storage result",
    "version": 1,
    "messages": [{"message_type": "InspectStorage", "params_schema": {"const": {}},
                  "data_schema": {"enum": [{"action": "prepare"}, {"action": "measure"}]},
                  "result_schema": {"type": "object"},
                  "example": {"params": {}, "data": {"action": "prepare"}, "result": {}}}],
}


@domain.handler("inspect", contract)
async def inspect(message):
    category = "fixed"
    params = {"category": category, "limit": 24, "page": False}
    if message.data["action"] == "prepare":
        for i in range(24):
            receipt = await domain.request("kernel.storage", "StorageInsert",
                {"category": category, "record_id": f"row-{i:02d}"}, {"text": ""}, timeout=10)
            if receipt["status"] != "completed" or receipt["data"].get("inserted") is not True:
                raise RuntimeError("small fixture seed did not commit")
    r = await domain.request("kernel.storage", "StorageQuery", params, {}, timeout=30)
    data = r["data"]
    encoded = json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    summary = {"message_id": r["message_id"], "status": r["status"], "bytes": len(encoded),
               "sha256": hashlib.sha256(encoded).hexdigest(), "count": data["count"],
               "keys": sorted(data), "record_ids": [x["record_id"] for x in data["items"]]}
    if message.data["action"] == "prepare":
        summary["small_result"] = data
    return summary


asyncio.run(domain.run_async())
