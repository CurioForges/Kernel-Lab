"use strict";

const fs = require("node:fs");
const { createHash } = require("node:crypto");
const [sdk, owner] = process.argv.slice(2);
const { AtelierDomain } = require(sdk);
const domain = new AtelierDomain(owner);
const sizes = [0, 1024, 8388608];
let pending;
const key = (n) => "proof-" + n + ".bin";
const digest = (b) => createHash("sha256").update(b).digest("hex");
const meta = (m) => [m.owner, m.virtual_path, m.size, m.object_id];
const contract = (kind, schema, example) => ({
  purpose: "Verify ordinary object visibility across confirmed close", version: 1,
  messages: [{message_type: kind, params_schema: {const: {}}, data_schema: schema,
    result_schema: {type: "object"}, example: {params: {}, data: example, result: {}}}]
});
async function visible(size) {
  const name = key(size);
  const listing = (await domain.listObjects()).objects.map(meta);
  let object;
  try {
    object = await domain.getObject(name);
  } catch (err) {
    if (err.status !== "execution_failed" || err.data?.error !== "object_not_found") throw err;
    return {present: false, listing, error: err.data.error};
  }
  const bytes = await fs.promises.readFile("vfs://" + name);
  return {present: true, listing, metadata: meta(object), sha256: digest(bytes)};
}
domain.handler("stage", async (msg) => {
  const {size, version} = msg.data;
  if (pending || (version === 1 && size !== 1024)) throw new Error("unexpected writer state");
  const payload = Buffer.alloc(size);
  for (let i = 0; i < size; i++) payload[i] = (i * 13 + 17 + version * 49) % 256;
  const handle = await fs.promises.open("vfs://" + key(size), "w");
  await handle.writeFile(payload);
  await handle.sync();
  pending = {size, handle};
  return {written_size: (await handle.stat()).size, visible: await visible(size)};
}, contract("Stage", {type: "object", required: ["size", "version"], additionalProperties: false,
  properties: {size: {enum: sizes}, version: {enum: [0, 1]}}}, {size: 1024, version: 0}));
domain.handler("commit", async () => {
  if (!pending) throw new Error("no staged file");
  const {size, handle} = pending;
  await handle.close();
  pending = undefined;
  return await visible(size);
}, contract("Commit", {const: {}}, {}));

domain.runAsync({onStart: () => domain.enableFileInterception()}).catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
