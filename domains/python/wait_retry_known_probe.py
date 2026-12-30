"""Public Python SDK result retry after a local wait timeout."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain

root = Path.cwd()
domain = AtelierDomain("source")
receipts = []

def save(name, value):
    path = root / name
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(value), encoding="utf-8")
    draft.replace(path)

@domain.on_receipt
def receipt(row):
    if row.get("target") == "target.finish":
        receipts.append({"id": row["message_id"], "status": row["status"], "data": row.get("data")})

@domain.handler("once", {"purpose":"Wait retry for known result", "version":1, "messages":[{
    "message_type":"Once", "params_schema":{"const":{}}, "data_schema":{"const":{}},
    "result_schema":{"type":"object"}, "example":{"params":{},"data":{},"result":{}}
}]})
async def once(_msg):
    baseline = domain.stats()
    mid = await domain.send("target.finish", "Finish", {}, {}, timeout=10)
    async with asyncio.timeout(18):
        while [r["status"] for r in receipts] != ["sent","received","started"]:
            await asyncio.sleep(.01)
        try:
            await domain.wait_result(mid, timeout=.25)
        except TimeoutError:
            pass
        else:
            raise AssertionError("gated wait unexpectedly returned")
        save("timed-out.json", {"id":mid,"outcome":"TimeoutError","stats":domain.stats(),"receipts":list(receipts),"baseline":baseline})
        while len(receipts) < 4:
            await asyncio.sleep(.01)
        save("terminal-not-consumed.json", {"id":mid,"stats":domain.stats(),"receipts":list(receipts)})
        while not (root/"retry-known-id").exists():
            await asyncio.sleep(.01)
        result = await domain.wait_result(mid, timeout=5)
        value = {"id":mid,"result":result,"stats":domain.stats(),"receipts":list(receipts)}
        save("retried.json", value)
        return value

asyncio.run(domain.run_async())
