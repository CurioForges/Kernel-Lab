"use strict";
const fs=require("node:fs");
const {AtelierDomain,DomainRequestError}=require(process.argv[2]);
const domain=new AtelierDomain("source"), receipts=[];
let waiting, timer;
function save(name,value){fs.writeFileSync(name+".tmp",JSON.stringify(value));fs.renameSync(name+".tmp",name);}
domain.onReceipt(r=>{if(r.target==="worker0.echo")receipts.push({id:r.message_id,seq:r.seq,status:r.status,data:r.data??null});});
domain.handler("ready",async()=>({ready:true}),{purpose:"Ordinary unbound wait control",version:1,messages:[{message_type:"Ready",params_schema:{const:{}},data_schema:{const:{}},result_schema:{type:"object"},example:{params:{},data:{},result:{}}}]});
domain.runAsync({onStart:async()=>{
  timer=setInterval(()=>{
    if(!waiting && fs.existsSync("go-send")){
      waiting=domain.send("worker0.echo","Echo",{},{id:"node-unbound-close",mode:"echo"}).then(
        id=>({unexpected_id:id}),err=>({status:err instanceof DomainRequestError?err.status:String(err),data:err.data??null,message_id:err.messageId??null}));
      save("pending.json",{stats:domain.stats(),receipts:[...receipts]});
    }
    if(waiting && fs.existsSync("go-close")){
      clearInterval(timer);
      save("close-request.json",{stats:domain.stats(),receipts:[...receipts],ns:process.hrtime.bigint().toString()});
      domain.shutdown();
    }
  },20);
},onClose:async()=>{
  save("on-close-entered.json",{stats:domain.stats(),ns:process.hrtime.bigint().toString()});
  const result=await waiting;
  save("wait-ended.json",{result,receipts:[...receipts],stats:domain.stats(),ns:process.hrtime.bigint().toString()});
}}).then(()=>save("normal-close-ended.json",{ended:true})).catch(err=>{clearInterval(timer);console.error(err);process.exitCode=1;});
