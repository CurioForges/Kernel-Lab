"""Ordinary 24-field inventory record with document-local field type references."""
import asyncio
import json
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

name,root=sys.argv[1:3]
root=Path(root)
domain=AtelierDomain(name)
plan=json.loads((root/'schema-plan.json').read_bytes())
contract={"purpose":"Validate a moderate ordinary inventory record","version":1,"messages":[{
 "message_type":"Inventory","params_schema":{"const":{}},"data_schema":plan['schema'],
 "result_schema":{"type":"integer"},"example":{"params":{},"data":plan['valid'],"result":24}}]}
@domain.handler('inventory',contract)
async def inventory(msg):
    with (root/'inventory-entries.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps({'id':msg.message_id,'data':msg.data})+'\n')
    return len(msg.data)
asyncio.run(domain.run_async())
