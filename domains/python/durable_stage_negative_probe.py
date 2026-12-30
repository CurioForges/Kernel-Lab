"""Record actual original SDK receipts and the independent durable stage."""
import asyncio
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

root = Path.cwd()
domain = AtelierDomain("source")

@domain.on_receipt
def observe(receipt):
    if receipt.get("target") != "worker0.echo":
        return
    mid = receipt["message_id"]
    with closing(sqlite3.connect((root / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        live = conn.execute("SELECT logical_id,message_id,seq,source_domain,target,policy,status FROM messages WHERE message_id=?", (mid,)).fetchall()
        outbox = conn.execute("SELECT delivery_id,frame FROM kernel_outbox WHERE delivery_id=?", (mid,)).fetchall()
        audit = conn.execute("SELECT status,data FROM audit WHERE message_id=?", (mid,)).fetchall()
        conn.rollback()
    row = {k: receipt.get(k) for k in ("message_id","logical_id","seq","status","target","data")}
    row["snapshot"] = {"live":live,"outbox":outbox,"audit":audit}
    with (root / "source-receipt.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps(row)+"\n")
        f.flush()
        os.fsync(f.fileno())

@domain.handler("drive", {"purpose":"Ordinary source SDK call","version":1,"messages":[
    {"message_type":"Drive","params_schema":{"const":{}},"data_schema":{"type":"object","required":["id"],"properties":{"id":{"type":"string"}},"additionalProperties":False},
     "result_schema":{"type":"object"},"example":{"params":{},"data":{"id":"sample"},"result":{}}}]})
async def drive(msg):
    mid = await domain.send("worker0.echo","Echo",{},{"id":msg.data["id"],"mode":"echo"},timeout=6)
    try:
        result = await domain.wait_result(mid,timeout=8)
    except DomainRequestError as exc:
        return {"id":mid,"result":None,"wait_error":{"status":exc.status,"data":exc.data,"message_id":exc.message_id}}
    return {"id":mid,"result":result,"wait_error":None}

asyncio.run(domain.run_async())
