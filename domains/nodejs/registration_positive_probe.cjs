"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [sdk, role, root] = process.argv.slice(2);
const {AtelierDomain} = require(sdk);
const domain = new AtelierDomain(role);
const schema = role === "nodesingle" ? {primary:["First"]} : {primary:["First","Second"],aux:["Aux"]};
for (const [handler,kinds] of Object.entries(schema)) {
  const messages = kinds.map(kind => {
    const data = {token:kind};
    const result = {role,handler,kind};
    return {message_type:kind,params_schema:{const:{}},data_schema:{const:data},
            result_schema:{const:result},example:{params:{},data,result}};
  });
  domain.handler(handler, async msg => {
    const kind = msg.data.token;
    const result = {role,handler,kind};
    fs.appendFileSync(path.join(root,"node-entries.jsonl"), JSON.stringify({id:msg.message_id,target:role+"."+handler,data:msg.data,result})+"\n");
    return result;
  }, {purpose:role+" "+handler,version:1,messages});
}
domain.runAsync().catch(e=>{console.error(e);process.exitCode=1;});
