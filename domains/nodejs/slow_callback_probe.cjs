"use strict";
const [sdk, role] = process.argv.slice(2);
const {AtelierDomain} = require(sdk);
const domain = new AtelierDomain(role);
const prefix = "lab-node-slow-callback-";
const fs = require("fs");
const entries = [];
function contract(kind) {
  return {purpose:"Lab synchronous Node callback",version:1,messages:[{
    message_type:kind,params_schema:{const:{}},data_schema:{type:"object"},
    result_schema:{type:"object"},example:{params:{},data:{},result:{}}}]};
}
function retain(callback,row) {
  if(row.source_domain !== "producer" || !String(row.message).startsWith(prefix)) return null;
  const token = row.message.slice(prefix.length);
  entries.push([callback,token,row]);
  return token;
}
if(role === "producer") {
  domain.handler("emit",async msg=>{
    domain.logger.info(prefix+msg.data.token);
    return {token:msg.data.token};
  },contract("Emit"));
} else {
  domain.onLog(row=>{
    const token=retain("first",row);
    if(role==="subject" && token==="slow") {
      fs.writeFileSync("slow-entered",String(Date.now()));
      const deadline=Date.now()+10000;
      while(!fs.existsSync("slow-release")) {
        if(Date.now()>deadline) throw new Error("fixture gate timeout");
        Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,10);
      }
      entries.push(["finished",token,row]);
      fs.writeFileSync("slow-finished",String(Date.now()));
    }
  });
  domain.onLog(row=>retain("second",row));
  domain.handler("state",async msg=>{
    const command=msg.data.command||"read";
    if(command==="cancel") await domain.unsubscribeLogs();
    else if(command==="subscribe") await domain.subscribeLogs();
    else if(command!=="read") throw new Error(command);
    return {entries:[...entries],command};
  },contract("State"));
}
domain.runAsync({onStart:async()=>{if(role!=="producer") await domain.subscribeLogs();}})
  .catch(e=>{console.error(e);process.exitCode=1;});

