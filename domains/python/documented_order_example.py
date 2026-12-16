import asyncio
from atelier_sdk import AtelierDomain

domain = AtelierDomain("order")

@domain.handler("create", {
    "purpose": "创建订单并写入本域存储",
    "version": 1,
    "messages": [{
        "message_type": "CreateOrder",
        "params_schema": {"const": {}},
        "data_schema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}},
        "result_schema": {"const": {"ok": True}},
        "example": {"params": {}, "data": {"id": "demo-1"}, "result": {"ok": True}},
    }],
})
async def on_create(msg):
    await domain.storage_insert(msg.data["id"], "sales_order", msg.data)
    return {"ok": True}

asyncio.run(domain.run_async())
