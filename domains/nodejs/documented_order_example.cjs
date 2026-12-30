const { AtelierDomain } = require("atelier-sdk");

const domain = new AtelierDomain("order");

domain.handler(
  "create",
  async (msg) => {
    await domain.storageInsert(msg.data.id, "sales_order", msg.data);
    return { ok: true };
  },
  {
    purpose: "创建订单并写入本域存储",
    version: 1,
    messages: [{
      message_type: "CreateOrder",
      params_schema: { const: {} },
      data_schema: { type: "object", required: ["id"], properties: { id: { type: "string" } } },
      result_schema: { const: { ok: true } },
      example: { params: {}, data: { id: "demo-1" }, result: { ok: true } },
    }],
  }
);

domain.run();
