"use strict";
const fs = require("node:fs");
const [sdk] = process.argv.slice(2);
const {AtelierDomain} = require(sdk);
const domain = new AtelierDomain("c4sender");
const contract = kind => ({purpose: "Ordinary Node file sender", version: 1, messages: [{
  message_type: kind, params_schema: {const: {}}, data_schema: {const: {}},
  result_schema: {type: "object"}, example: {params: {}, data: {}, result: {}}
}]});
domain.handler("prepare", async () => {
  const bytes = Buffer.alloc(1048576);
  for (let i = 0; i < bytes.length; ++i) bytes[i] = i % 256;
  await fs.promises.writeFile("vfs://shared.bin", bytes);
  const meta = await domain.getObject("shared.bin");
  return {owner: meta.owner, path: meta.virtual_path, size: meta.size};
}, contract("Prepare"));
domain.handler("transfer", async () => {
  const handle = await fs.promises.open("vfs://shared.bin", "r");
  try {
    const mid = await domain.send("c4receiver.receive", "Receive", {}, {files: [{ref: handle}]}, {timeout: 15000});
    const result = await domain.waitResult(mid, {timeout: 15000});
    return {sent_id: mid, result};
  } finally { await handle.close(); }
}, contract("Transfer"));
domain.runAsync({onStart: () => domain.enableFileInterception()}).catch(e => {
  console.error(e);
  process.exitCode = 1;
});
