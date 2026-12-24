"""Public Python SDK log startup subscription and ordinary producer."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

role=sys.argv[1]
domain=AtelierDomain(role)
PREFIX="lab-start-hook-log-"
def contract(kind):
    return {"purpose":"Lab log startup hook", "version":1,"messages":[{
        "message_type":kind,"params_schema":{"const":{}},"data_schema":{"type":"object"},
        "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}

if role == "loghook":
    @domain.on_log
    def receive(row):
        if row.get("message","").startswith(PREFIX):
            with Path("hook-live.jsonl").open("a",encoding="utf-8") as out:
                out.write(json.dumps(row)+"\n")

    @domain.on_receipt
    def receipt(row):
        if row.get("target")=="kernel.logger":
            with Path("hook-receipts.jsonl").open("a",encoding="utf-8") as out:
                out.write(json.dumps(row)+"\n")

    @domain.handler("ready",contract("Ready"))
    async def ready(msg):
        return {"ready": True}

    async def start():
        result=await domain.subscribe_logs()
        Path("hook-start-result.json").write_text(json.dumps(result),encoding="utf-8")
else:
    @domain.handler("emit",contract("Emit"))
    async def emit(msg):
        marker=PREFIX+msg.data["label"]
        domain.logger.info(marker)
        with Path("hook-executions.jsonl").open("a",encoding="utf-8") as out:
            out.write(json.dumps({"id":msg.message_id,"marker":marker})+"\n")
        return {"marker":marker}

    async def start():
        pass

asyncio.run(domain.run_async(on_start=start))
