"use strict";
const fs=require("node:fs");
const {AtelierDomain,DomainRequestError}=require(process.argv[2]);
const domain=new AtelierDomain("source");
const receipts=[];
let waiting, timer;
function save(name,value){fs.writeFileSync(name+".tmp",JSON.stringify(value));fs.renameSync(name+".tmp",name);}
domain.onReceipt(r=>{if(r.target==="target.finish"){receipts.push({id:r.message_id,status:r.status,data:r.data??null});if(r.status==="started")save("started-receipts.json",[...receipts]);}});
domain.handler("submit",async()=>{
  const mid=await domain.send("target.finish","Finish",{},{},{timeout:5});
  waiting=domain.waitResult(mid).then(value=>({unexpected:value}),err=>({
    status:err instanceof DomainRequestError?err.status:String(err),data:err.data??null
  }));
  // The call above has entered waitResult synchronously and is now pending.
  save("wait-entered.json",{id:mid,stats:domain.stats()});
  timer=setInterval(()=>{
    if(fs.existsSync("go-close")){
      clearInterval(timer);
      save("close-request.json",{id:mid,receipts:[...receipts],ns:process.hrtime.bigint().toString()});
      domain.shutdown();
    }
  },20);
  return {id:mid};
},{purpose:"Normal close while waiting on a known peer request",version:1,messages:[{
  message_type:"Submit",params_schema:{const:{}},data_schema:{const:{}},result_schema:{type:"object"},
  example:{params:{},data:{},result:{}}
}]});
domain.runAsync({onClose:async()=>{
  if(!waiting) throw Error("missing waiter");
  save("on-close-entered.json",{ns:process.hrtime.bigint().toString(),stats:domain.stats()});
  const result=await waiting;
  save("wait-ended.json",{result,receipts:[...receipts],ns:process.hrtime.bigint().toString(),stats:domain.stats()});
}}).then(()=>save("normal-close-ended.json",{ended:true})).catch(e=>{clearInterval(timer);console.error(e);process.exitCode=1;});


