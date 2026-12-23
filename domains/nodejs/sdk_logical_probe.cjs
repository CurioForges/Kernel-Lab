"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [entry, role, root] = process.argv.slice(2);
const { AtelierDomain } = require(entry);
const domain = new AtelierDomain(role);
const contract = (kind) => ({
  purpose: "Route one laboratory message", version: 1, messages: [{
    message_type: kind, params_schema: {const: {}}, data_schema: {type: "object"},
    result_schema: {type: "object"}, example: {params: {}, data: {}, result: {}}
  }]
});

domain.handler("work", async (msg) => {
  const row = {receiver: role, id: msg.message_id, logical_id: msg.logical_id, input: msg.data};
  for (const suffix of ["entries", "effects"]) {
    fs.appendFileSync(path.join(root, role + "-" + suffix + ".jsonl"), JSON.stringify(row) + "\n");
  }
  return {echo: msg.data};
}, contract("Work"));

domain.handler("drive", async (msg) => {
  const mid = await domain.send(msg.data.target, "Work", {}, msg.data.input, {timeout: 6000});
  const reply = await domain.waitResult(mid, {timeout: 6000});
  return {sent_id: mid, result: reply};
}, contract("Drive"));

domain.runAsync().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
