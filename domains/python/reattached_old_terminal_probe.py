"""Ordinary same-name reconnection with a delivered request still in flight."""
import asyncio
import json
import os
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain, DomainRequestError

role, generation, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": kind, "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type":"object"},
         "result_schema": {"type":"object"}, "example":{"params":{},"data":{},"result":{}}}]}


def record(name, row):
    with (root / (name+".jsonl")).open("a", encoding="utf-8") as out:
        out.write(json.dumps(row)+"\n")
        out.flush()
        os.fsync(out.fileno())


if role == "target":
    @domain.handler("work",contract("Work"))
    async def work(msg):
        marker=msg.data["marker"]
        entry={"id":msg.message_id,"marker":marker,"pid":os.getpid()}
        record("entries",entry)
        if marker=="old":
            deadline=asyncio.get_running_loop().time()+40
            while not (root/"release-old").exists():
                if asyncio.get_running_loop().time()>=deadline:
                    raise TimeoutError("release gate expired")
                await asyncio.sleep(.025)
        record("effects",entry)
        return {"marker":marker,"pid":os.getpid()}
else:
    @domain.handler("drive",contract("Drive"))
    async def drive(msg):
        mid=await domain.send("target.work","Work",{},{"marker":generation},timeout=8)
        result=await domain.wait_result(mid,timeout=35)
        domain.forget_result(mid)
        return {"id":mid,"result":result}

    @domain.handler("inspect",contract("Inspect"))
    async def inspect(msg):
        old=msg.data.get("old")
        observed=None
        if old:
            try:
                await domain.wait_result(old,timeout=.5)
                observed="unexpected_result"
            except DomainRequestError as e:
                observed=e.status
        sample={"pid":os.getpid(),"generation":generation,"stats":domain.stats(),"old_lookup":observed}
        record("source-inspections",sample)
        return sample


asyncio.run(domain.run_async())
