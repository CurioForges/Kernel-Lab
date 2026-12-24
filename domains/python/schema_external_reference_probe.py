"""Ordinary external schema reference is outside the frozen local-reference subset."""
import asyncio
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain, DomainRequestError

role=sys.argv[1]
domain=AtelierDomain(role)

def definition(name,schema):
    return {"name":name,"purpose":"Ordinary schema reference fixture","version":1,
            "messages":[{"message_type":"Count","params_schema":{"const":{}},
                         "data_schema":schema,"result_schema":{"type":"integer"},
                         "example":{"params":{},"data":7,"result":7}}]}

local=definition("local",{"$defs":{"value":{"type":"integer"}},"$ref":"#/$defs/value"})

@domain.handler("local",{k:v for k,v in local.items() if k!="name"})
async def count(msg):
    with Path("entries.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps({"id":msg.message_id,"value":msg.data})+"\n")
    return msg.data

@domain.handler("check",{"purpose":"External schema reference declaration","version":1,
    "messages":[{"message_type":"Check","params_schema":{"const":{}},"data_schema":{"const":{}},
    "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def check(msg):
    candidate=definition("external",{"$ref":"urn:atelier-lab:external-schema"})
    try:
        reply=await domain.request("kernel.registry","RegisterHandlers",{"handlers":[candidate]},timeout=5)
    except DomainRequestError as exc:
        reply={"status":exc.status,"data":exc.data,"message_id":exc.message_id}
    return {"candidate":candidate,"receipt":reply}

asyncio.run(domain.run_async())
