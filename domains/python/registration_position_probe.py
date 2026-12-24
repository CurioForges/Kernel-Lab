"""Check ordinary mixed registration with invalid entries in two positions."""
import asyncio,json,sys
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError
role,root=sys.argv[1:3]
root=Path(root)
domain=AtelierDomain(role)
def contract(name):
    return {"name":name,"purpose":"Ordinary registration position "+name,"version":1,
            "messages":[{"message_type":"Check","params_schema":{"const":{}},
                "data_schema":{"const":{}},"result_schema":{"type":"object"},
                "example":{"params":{},"data":{},"result":{}}}]}
@domain.handler("existing",{k:v for k,v in contract("existing").items() if k!="name"})
async def existing(msg):
    row={"message_id":msg.message_id,"handler":"existing"}
    with (root/"entries.jsonl").open("a",encoding="utf8") as f:
        f.write(json.dumps(row)+"\n")
    return {"existing":True}
@domain.handler("attempt",{k:v for k,v in contract("attempt").items() if k!="name"})
async def attempt(msg):
    results=[]
    for pos in ("first","middle"):
        names=[pos+"_left",pos+"_right",pos+"_bad"]
        bad=contract(names[2]);bad["purpose"]=""
        batch=[bad,contract(names[0]),contract(names[1])] if pos=="first" else [contract(names[0]),bad,contract(names[1])]
        req={"handlers":batch}
        before=await domain.request("kernel.registry","QueryHandlers",{"domain":role,"view":"full"})
        try:
            reply=await domain.request("kernel.registry","RegisterHandlers",req)
        except DomainRequestError as exc:
            reply={"status":exc.status,"data":exc.data,"message_id":exc.message_id}
        after=await domain.request("kernel.registry","QueryHandlers",{"domain":role,"view":"full"})
        results.append({"position":pos,"batch":batch,"before":before["data"],"receipt":reply,"after":after["data"]})
    return {"results":results}
asyncio.run(domain.run_async())
