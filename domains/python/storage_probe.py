"""SDK storage fixture: preserve each actual receipt outside the kernel's database."""
import asyncio
import json
import os
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain, DomainRequestError

role, directory = sys.argv[1:3]
root = Path(directory)
domain = AtelierDomain(role)
contract = {'purpose':'Exercise public storage operations','version':1,'messages':[{'message_type':'StorageOps','params_schema':{'const':{}},'data_schema':{'type':'object'},'result_schema':{'type':'object'},'example':{'params':{},'data':{'ops':[]},'result':{'receipts':[]}}}]}

@domain.handler('ops',contract)
async def ops(msg):
    receipts=[]
    for op in msg.data['ops']:
        kind=op['type']
        if kind not in {'StorageInsert','StorageUpdate','StorageDelete','StorageQuery'}:
            raise ValueError('not a storage operation')
        try:
            receipt=await domain.request('kernel.storage',kind,op['params'],op.get('data',{}),timeout=10)
        except DomainRequestError as exc:
            receipt={'status':exc.status,'data':exc.data,'message_id':exc.message_id}
        row={'operation':op,'receipt':receipt}
        with (root/(role+'-receipts.jsonl')).open('a',encoding='utf-8') as f:
            f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
        receipts.append(receipt)
    return {'receipts':receipts}

asyncio.run(domain.run_async())
