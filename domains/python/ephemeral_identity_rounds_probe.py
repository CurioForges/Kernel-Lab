"""Bounded ordinary Ephemeral calls and exact public retention-counter samples."""
import asyncio,json,sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role=sys.argv[1]
domain=AtelierDomain(role)
def contract(kind):
    return {"purpose":"Observe ordinary ephemeral identity cleanup","version":1,"messages":[
        {"message_type":kind,"params_schema":{"const":{}},"data_schema":{"type":"object"},
         "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}
def record(name,row):
    with Path(name+".jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps(row)+"\n")
if role=="ephemeral_worker":
    @domain.handler("work",contract("Ephemeral"))
    async def work(msg):
        row={"id":msg.message_id,"marker":msg.data["marker"]}
        record("effects",row)
        return {"marker":row["marker"]}
else:
    @domain.on_receipt
    def observe(r):
        if r.get("target") in ("kernel.runtime","ephemeral_worker.work"):
            record("stages",{k:r.get(k) for k in ("message_id","logical_id","seq","target","policy","status","data")})
    @domain.handler("drive",contract("Drive"))
    async def drive(_):
        async def sample():
            return await domain.request("kernel.runtime","QueryRuntime",{"domain":"ephemeral_worker"},{},timeout=8)
        snapshots=[await sample()]
        results=[]
        for n in (3,4,5):
            for _ in range(n):
                marker="ephemeral-"+str(len(results))
                mid=await domain.send("ephemeral_worker.work","Ephemeral",{},{"marker":marker},timeout=8)
                reply=await domain.wait_result(mid,timeout=8)
                results.append({"id":mid,"marker":marker,"receipt":reply})
            snapshots.append(await sample())
        return {"snapshots":snapshots,"results":results}
asyncio.run(domain.run_async())
