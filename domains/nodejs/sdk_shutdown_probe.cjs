"use strict";
const fs=require("node:fs");
const [sdk,role]=process.argv.slice(2);
const {AtelierDomain,DomainRequestError}=require(sdk);
const domain=new AtelierDomain(role);
const contract={purpose:"Lab ordinary shutdown control",version:1,messages:[{message_type:"EchoShutdown",params_schema:{const:{}},data_schema:{type:"object"},result_schema:{type:"object"},example:{params:{},data:{},result:{}}}]};
domain.handler("echo",async msg=>{
  fs.appendFileSync("shutdown-target.jsonl",JSON.stringify({id:msg.message_id,token:msg.data.token})+"\n");
  return msg.data;
},contract);
function publish(name,value){fs.writeFileSync(name+".tmp",JSON.stringify(value));fs.renameSync(name+".tmp",name);}
let timer;
domain.runAsync({onStart:async()=>{
  if(role!=="subject")return;
  publish("before.json",await domain.request("target.echo","EchoShutdown",{},{token:"before"},{timeout:5000}));
  timer=setInterval(()=>{if(fs.existsSync("normal-shutdown")){clearInterval(timer);domain.shutdown();}},20);
},onClose:async()=>{
  if(role!=="subject")return;
  if(!fs.existsSync("normal-shutdown"))throw Error("shutdown gate absent");
  const before=domain.stats(),attempts=[];
  for(const method of ["send","request"]){
    try{await domain[method]("target.echo","EchoShutdown",{},{token:"closed-"+method},{timeout:1000});throw Error("unexpected acceptance");}
    catch(err){if(!(err instanceof DomainRequestError))throw err;attempts.push({method,status:err.status,data:err.data});}
  }
  publish("after.json",{attempts,before,after:domain.stats()});
}}).catch(e=>{clearInterval(timer);console.error(e);process.exitCode=1;});
