"""An isolated candidate exits after SDK registration succeeds, before Ready."""
import asyncio,json,os
from pathlib import Path
from atelier_sdk import AtelierDomain

root=Path.cwd()
domain=AtelierDomain("worker0")
receipts=[]
def save(name,row):
    p=root/name;t=p.with_suffix(".tmp");t.write_text(json.dumps(row),encoding="utf8");t.replace(p)

@domain.on_receipt
def observe(r):
    if r.get("target")=="kernel.registry" and r.get("message_type")=="RegisterHandlers":
        receipts.append({k:r.get(k) for k in ("target","message_type","message_id","status","data")})

@domain.handler("candidate_only",{"purpose":"Synthetic candidate-only route", "version":1,"messages":[{"message_type":"Candidate","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"const":{"ok":True}},"example":{"params":{},"data":{},"result":{"ok":True}}}]})
async def candidate(_):
    (root/"candidate-effect").touch();return {"ok":True}

async def start():
    assert any(r["status"]=="completed" for r in receipts), receipts
    save("registered-before-ready.json",{"pid":os.getpid(),"receipts":receipts,"managed_ready":os.environ.get("ATELIER_MANAGED_READY")=="1"})
    for _ in range(600):
        if (root/"exit-before-ready").exists():
            save("about-to-exit.json",{"pid":os.getpid(),"code":37,"returned_on_start":False})
            os._exit(37)  # Own synthetic process only, not a startup exception/Ready error frame.
        await asyncio.sleep(.01)
    raise RuntimeError("fixture gate timeout")

asyncio.run(domain.run_async(on_start=start))
