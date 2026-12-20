"use strict";
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const [sdk, root] = process.argv.slice(2);
const {AtelierDomain} = require(sdk);
const domain = new AtelierDomain("c4receiver");
const contract = (kind, example) => ({purpose: "Read a Python VFS handle in Node", version: 1, messages: [{
  message_type: kind, params_schema: {const: {}}, data_schema: {type: "object"},
  result_schema: {type: "object"}, example: {params: {}, data: example, result: {}}
}]});
async function measure(handle) {
  const hash = createHash("sha256");
  const buffer = Buffer.alloc(65536);
  let size = 0;
  try {
    for (;;) {
      const {bytesRead} = await handle.read(buffer, 0, buffer.length, size);
      if (!bytesRead) break;
      hash.update(buffer.subarray(0, bytesRead));
      size += bytesRead;
    }
    return {size, sha256: hash.digest("hex")};
  } finally { await handle.close(); }
}
domain.handler("prepare", async () => {
  await fs.promises.writeFile("vfs://shared.bin", Buffer.from("node-local-control"), {flag: "w"});
  const obj = await domain.getObject("shared.bin");
  return {owner: obj.owner, path: obj.virtual_path, size: obj.size};
}, contract("Prepare", {}));
domain.handler("receive", async (msg) => {
  const handle = msg.data.files[0].ref;
  const meta = {owner: handle.owner, path: handle.virtual_path};
  const remote = {...meta, ...await measure(handle)};
  const own = await measure(await fs.promises.open("vfs://shared.bin", "r"));
  const result = {remote, own};
  fs.writeFileSync(path.join(root, "node-execution.json"), JSON.stringify({mid: msg.message_id, result}), {flag: "wx"});
  for (let i = 0; i < 1000; i++) {
    if (fs.existsSync(path.join(root, "release")) ) return result;
    await new Promise(resolve => setTimeout(resolve, 10));
  }
  throw new Error("observation gate timed out");
}, contract("Receive", {files: []}));
domain.runAsync({onStart: () => domain.enableFileInterception()}).catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
