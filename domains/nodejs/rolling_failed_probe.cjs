"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [entry, gen, root] = process.argv.slice(2);
const { AtelierDomain } = require(entry);
const domain = new AtelierDomain("worker");
const key = gen === "old" ? "legacy" : "current";
const resultKey = gen + "_result";

function schema(name) {
  return {type: "object", required: [name], additionalProperties: false,
          properties: {[name]: {type: "string"}}};
}

function record(stage, msg) {
  const row = {id: msg.message_id, generation: gen, input: msg.data[key]};
  fs.appendFileSync(path.join(root, gen + "-" + stage + ".jsonl"), JSON.stringify(row) + "\n");
}

async function gate(name) {
  for (let i = 0; i < 2000; i++) {
    if (fs.existsSync(path.join(root, name))) return;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  throw new Error("lab fixture gate expired");
}

domain.handler("work", async (msg) => {
  fs.writeFileSync(path.join(root, "failed-candidate-business-entry"), "", {flag: "wx"});
  record("entered", msg);
  if (gen === "old" && msg.data[key] === "held") await gate("release-old");
  record("effect", msg);
  return {[resultKey]: msg.data[key]};
}, {purpose: "Versioned Node worker", version: 1, messages: [{
  message_type: "Work", params_schema: {const: {}}, data_schema: schema(key),
  result_schema: schema(resultKey), example: {params: {}, data: {[key]: "sample"}, result: {[resultKey]: "sample"}}
}]});

domain.runAsync({onStart: async () => {
  if (gen === "new") {
    fs.writeFileSync(path.join(root, "failed-candidate.pid"), String(process.pid), {flag: "wx"});
    await gate("allow-candidate-failure");
    fs.writeFileSync(path.join(root, "candidate-failure-triggered"), "", {flag: "wx"});
    throw new Error("lab candidate onStart rejected");
  }
}}).catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
