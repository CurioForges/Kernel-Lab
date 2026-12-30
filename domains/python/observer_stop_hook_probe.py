"""Normal public Python observer subscription shutdown, with ordinary independent control."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
PREFIX = "lab-stop-hook-observer-"
gate_task = None
unsubscribe_result = None

def publish(path, obj):
    tmp=Path(path+".tmp")
    tmp.write_text(json.dumps(obj),encoding="utf-8")
    tmp.replace(path)

def append(path, obj):
    with Path(path).open("a",encoding="utf-8") as out:
        out.write(json.dumps(obj)+"\n")

def contract(kind):
    return {"purpose":"Lab ordinary observer lifecycle", "version":1, "messages":[{
        "message_type":kind,"params_schema":{"const":{}},"data_schema":{"type":"object"},
        "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}

if role != "producer":
    @domain.on_observation
    def receive(row):
        if row.get("target")=="producer.emit" and row.get("status")=="completed":
            append(role+"-live.jsonl",row)

    @domain.on_receipt
    def receipt(row):
        if row.get("target")=="kernel.observer":
            append(role+"-receipts.jsonl",row)

    @domain.handler("ready",contract("Ready"))
    async def ready(msg):
        return {"ready":True}

    async def gates():
        global unsubscribe_result
        for _ in range(1000):
            if Path("unsubscribe-gate").exists():
                unsubscribe_result=await domain.unsubscribe_observer()
                publish("unsubscribe-result.json",unsubscribe_result)
                break
            await asyncio.sleep(.02)
        else:
            raise RuntimeError("unsubscribe gate missing")
        for _ in range(1000):
            if Path("stop-gate").exists():
                domain.shutdown()
                return
            await asyncio.sleep(.02)
        raise RuntimeError("stop gate missing")

    async def start():
        global gate_task
        publish(role+"-start.json",await domain.subscribe_observer())
        if role=="subject":
            gate_task=asyncio.create_task(gates())

    async def close():
        if role!="subject":
            return
        assert Path("stop-gate").exists()
        before=domain.stats()
        try:
            await asyncio.wait_for(domain.unsubscribe_observer(),1)
        except DomainRequestError as err:
            attempt={"status":err.status,"data":err.data}
        else:
            raise AssertionError("closed unsubscribe unexpectedly accepted")
        publish("close-proof.json",{"unsubscribe":unsubscribe_result,"attempt":attempt,
                                   "before":before,"after":domain.stats()})
else:
    @domain.handler("emit",contract("Emit"))
    async def emit(msg):
        marker=PREFIX+msg.data["label"]
        append("executions.jsonl",{"id":msg.message_id,"marker":marker})
        return {"marker":marker}

    async def start():
        pass

    async def close():
        pass

asyncio.run(domain.run_async(on_start=start,on_close=close))
