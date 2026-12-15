"use strict";
const { AtelierDomain } = require(process.argv[2]);
const domain = new AtelierDomain("nodeprobe");

domain.handler("observe", async (msg) => {
  return domain.queryObserver(msg.data);
}, {
  purpose: "Exercise the official Node SDK observer parameter passthrough",
  version: 1,
  messages: [{
    message_type: "Observe", params_schema: { const: {} }, data_schema: { type: "object" },
    result_schema: { type: "object" }, example: { params: {}, data: {}, result: {} }
  }]
});

domain.runAsync().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
