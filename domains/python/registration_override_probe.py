"""Request ordinary schema replacement in a rejected mixed registration."""
import asyncio,json,sys
from pathlib import Path
from atelier_sdk import AtelierDomain,DomainRequestError
role,root=sys.argv[1:3]
root=Path(root)
domain=AtelierDomain(role)
def contract(name,kind,version=1,purpose=None):
    return {"name":name,"purpose":purpose if purpose is not None else "Ordinary "+name,
            "version":version,"messages":[{"message_type":kind,"params_schema":{"const":{}},
            "data_schema":{"const":{}},"result_schema":{"type":"object"},
            "example":{"params":{},"data":{},"result":{}}}]}
@domain.handler("existing",{k:v for k,v in contract("existing","Old").items() if k!="name"})
async def existing(msg):
    with (root/"entries.jsonl").open("a",encoding="utf8") as f:
        f.write(json.dumps({"id":msg.message_id,"kind":msg.message_type})+"\n")
    return {"old":True}
@domain.handler("attempt",{k:v for k,v in contract("attempt","Attempt").items() if k!="name"})
async def attempt(msg):
    batch=[contract("existing","New",2),contract("candidate","New"),contract("invalid","New",purpose="")]
    before=await domain.request("kernel.registry","QueryHandlers",{"domain":role,"view":"full"})
    try:
        receipt=await domain.request("kernel.registry","RegisterHandlers",{"handlers":batch})
    except DomainRequestError as exc:
        receipt={"status":exc.status,"data":exc.data,"message_id":exc.message_id}
    after=await domain.request("kernel.registry","QueryHandlers",{"domain":role,"view":"full"})
    return {"batch":batch,"before":before["data"],"after":after["data"],"receipt":receipt}
asyncio.run(domain.run_async())
