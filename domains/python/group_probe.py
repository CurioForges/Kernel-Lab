"""One SDK domain plus a descendant in its original Linux process group."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from atelier_sdk import AtelierDomain

root=Path(sys.argv[1]); domain=AtelierDomain('group')
contract={'purpose':'isolated process group fixture','version':1,'messages':[{'message_type':'Probe','params_schema':{'const':{}},'data_schema':{'const':{}},'result_schema':{'type':'object'},'example':{'params':{},'data':{},'result':{}}}]}

@domain.handler('probe',contract)
async def probe(msg):
    return {'pid':os.getpid()}

async def start():
    child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)',str(root)])
    witness=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)',str(root)])
    evidence={'parent':os.getpid(),'child':child.pid,'witness':witness.pid,'group':os.getpgrp()}
    temp=root/'group.tmp';temp.write_text(json.dumps(evidence)+'\n');temp.replace(root/'group-executions.jsonl')

asyncio.run(domain.run_async(on_start=start))
