"use strict";
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const [sdk, role, root] = process.argv.slice(2);
const {AtelierDomain} = require(sdk);
if (!["nodefiles", "nodereceiver"].includes(role)) throw new Error("invalid fixture role");
const domain = new AtelierDomain(role);
const contract = (kind, example = {}) => ({
  purpose: "Ordinary Node file reference interoperability", version: 1,
  messages: [{message_type:kind, params_schema:{const:{}}, data_schema:{type:"object"},
    result_schema:{type:"object"}, example:{params:{},data:example,result:{}}}]
});
async function measure(handle) {
  const hash = createHash("sha256");
  const buf = Buffer.alloc(65536);
  let size = 0;
  try {
    for (;;) {
      const {bytesRead} = await handle.read(buf, 0, buf.length, size);
      if (!bytesRead) break;
      size += bytesRead;
      hash.update(buf.subarray(0, bytesRead));
    }
    return {size, sha256:hash.digest("hex")};
  } finally { await handle.close(); }
}
domain.handler("prepare", async () => {
  const bytes = role === "nodefiles" ? Buffer.alloc(1048576) : Buffer.from("node-local-control");
  if (role === "nodefiles") for(let i=0;i<bytes.length;i++) bytes[i] = i%256;
  await fs.promises.writeFile("vfs://shared.bin", bytes);
  const meta = await domain.getObject("shared.bin");
  return {owner:meta.owner,path:meta.virtual_path,size:meta.size};
}, contract("Prepare"));
if (role === "nodefiles") {
  domain.handler("transfer", async () => {
    const handle = await fs.promises.open("vfs://shared.bin","r");
    try {
      const mid = await domain.send("nodereceiver.receive","Receive",{}, {files:[{ref:handle}]},{timeout:15000});
      return {sent_id:mid,result:await domain.waitResult(mid,{timeout:15000})};
    } finally { await handle.close(); }
  }, contract("Transfer"));
} else {
  domain.handler("receive", async msg => {
    const handle=msg.data.files[0].ref;
    const remote={owner:handle.owner,path:handle.virtual_path,...await measure(handle)};
    const ownMeta=await domain.getObject("shared.bin");
    const own={owner:ownMeta.owner,path:ownMeta.virtual_path,...await measure(await fs.promises.open("vfs://shared.bin","r"))};
    const result={remote,own};
    fs.writeFileSync(path.join(root,"node-received.json"), JSON.stringify({message_id:msg.message_id,result}), {flag:"wx"});
    return result;
  },contract("Receive",{files:[]}));
}
domain.runAsync({onStart:()=>domain.enableFileInterception()}).catch(e=>{console.error(e);process.exitCode=1;});
