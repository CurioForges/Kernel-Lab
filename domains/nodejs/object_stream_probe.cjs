"use strict";
const fs = require("node:fs");
const { createHash } = require("node:crypto");
const [sdk, owner] = process.argv.slice(2);
const { AtelierDomain } = require(sdk);
const domain = new AtelierDomain(owner);
const size = 268435456, chunkSize = 262144, name = "stream-268435456.bin";
const virtual = "vfs://" + name;
domain.handler("measure", async () => {
  const writer = await fs.promises.open(virtual, "w");
  const buf = Buffer.alloc(chunkSize);
  let written = 0;
  for (let i = 0; written < size; i++) {
    const seed = createHash("sha256").update("lab-block-" + String(i).padStart(4, "0")).digest();
    buf.fill(seed);
    let offset = 0;
    while (offset < buf.length) {
      const {bytesWritten} = await writer.write(buf, offset, buf.length - offset, written);
      if (bytesWritten <= 0) throw new Error("write made no progress");
      offset += bytesWritten;
      written += bytesWritten;
    }
  }
  await writer.sync();
  await writer.close();
  const object = await domain.getObject(name);
  const digest = createHash("sha256");
  const reader = await fs.promises.open(virtual, "r");
  let read = 0;
  try {
    for (;;) {
      const {bytesRead} = await reader.read(buf, 0, buf.length, read);
      if (bytesRead === 0) break;
      read += bytesRead;
      digest.update(buf.subarray(0, bytesRead));
    }
  } finally {
    await reader.close();
  }
  return {written, read, sha256: digest.digest("hex"), metadata: [object.owner, object.virtual_path, object.size]};
}, {purpose: "Measure exact ordinary bytes through the Node VFS", version: 1,
  messages: [{message_type: "ObjectSize", params_schema: {const: {}}, data_schema: {const: {}},
    result_schema: {type: "object"}, example: {params: {}, data: {}, result: {}}}]});
domain.runAsync({onStart: () => domain.enableFileInterception()}).catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
