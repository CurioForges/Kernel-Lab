"use strict";
const fs=require("node:fs");
const {AtelierDomain,DomainRequestError}=require(process.argv[2]);
const domain=new AtelierDomain("source");
const receipts=[];
const pause=()=>new Promise(resolve=>setTimeout(resolve,10));
function save(name,value){fs.writeFileSync(name+".tmp",JSON.stringify(value)); fs.renameSync(name+".tmp",name);}
domain.onReceipt(row=>{
    if(row.target==="target.finish") receipts.push({id:row.message_id,status:row.status,data:row.data??null});
});
const contract={purpose:"Node known ID local wait retry",version:1,messages:[{
    message_type:"Once",params_schema:{const:{}},data_schema:{const:{}},result_schema:{type:"object"},
    example:{params:{},data:{},result:{}}
}]};
domain.handler("once",async()=>{
    const baseline=domain.stats();
    const mid=await domain.send("target.finish","Finish",{},{},{timeout:10});
    if(typeof mid!=="string"||!mid) throw Error("missing authoritative ID");
    const deadline=Date.now()+18000;
    async function until(fn){while(!fn()){if(Date.now()>deadline) throw Error("gate timeout");await pause();}}
    await until(()=>receipts.map(r=>r.status).join(",")==="sent,received,started");
    try{await domain.waitResult(mid,{timeout:0.25});throw Error("gated wait returned");}
    catch(e){if(!(e instanceof DomainRequestError)||e.status!=="timeout")throw e;}
    save("timed-out.json",{id:mid,outcome:"timeout",stats:domain.stats(),receipts:[...receipts],baseline});
    await until(()=>receipts.length===4);
    save("terminal-not-consumed.json",{id:mid,stats:domain.stats(),receipts:[...receipts]});
    await until(()=>fs.existsSync("retry-known-id"));
    const result=await domain.waitResult(mid,{timeout:5});
    const value={id:mid,result,stats:domain.stats(),receipts:[...receipts]};
    save("retried.json",value);
    return value;
},contract);
domain.runAsync().catch(e=>{console.error(e);process.exitCode=1;});