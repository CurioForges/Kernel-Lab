"""One gated normal write and one overlapping page query using public SDK calls."""
import asyncio
import json
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

domain=AtelierDomain("pagewindow")
contract={"purpose":"Observe a normal page alongside one write","version":1,"messages":[
    {"message_type":"Exercise","params_schema":{"const":{}},"data_schema":{"type":"object"},
     "result_schema":{"type":"object"},"example":{"params":{},"data":{"action":"seed"},"result":{}}}]}
order={"column":"data","key":"rank","type":"integer","direction":"asc"}
async def request(kind,params,data):
    return await domain.request("kernel.storage",kind,params,data,timeout=10)

async def page():
    return await request("StorageQuery",{"page":True,"category":"proof","order_by":order,"cursor":None,"limit":2},{})

@domain.handler("exercise",contract)
async def exercise(msg):
    action=msg.data["action"]
    if action=="seed":
        out=[]
        for ident,rank in (("a",10),("b",20),("c",30),("d",40)):
            out.append(await request("StorageInsert",{"record_id":ident,"category":"proof"},{"rank":rank,"marker":"old-"+ident}))
        return {"receipts":out}
    if action=="page":
        return {"receipt":await page()}
    assert action=="race"
    gate=asyncio.Event()
    ready=[asyncio.Event(),asyncio.Event()]
    async def writer():
        ready[0].set()
        await gate.wait()
        start=time.monotonic_ns()
        result=await request("StorageUpdate",{"record_id":"c","patch":False},{"rank":5,"marker":"new-c"})
        return {"kind":"write","start_ns":start,"end_ns":time.monotonic_ns(),"receipt":result}
    async def reader():
        ready[1].set()
        await gate.wait()
        start=time.monotonic_ns()
        result=await page()
        return {"kind":"page","start_ns":start,"end_ns":time.monotonic_ns(),"receipt":result}
    work=[asyncio.create_task(writer()),asyncio.create_task(reader())]
    await asyncio.gather(*(r.wait() for r in ready))
    gate_ns=time.monotonic_ns()
    gate.set()
    pair=await asyncio.gather(*work)
    result={"gate_ns":gate_ns,"pair":pair}
    Path("page-race.json").write_text(json.dumps(result),encoding="utf8")
    return result

asyncio.run(domain.run_async())
