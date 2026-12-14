"""Synthetic raw IPC producer and paused consumer."""
import hashlib
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

TERMINAL={'completed','execution_failed','target_invalid','contract_invalid','response_contract_invalid'}

def send(s, row):
    s.sendall((json.dumps(row,separators=(',',':'))+'\n').encode())

def recv(r):
    line=r.readline()
    if not line: raise EOFError('fixture endpoint closed')
    return json.loads(line)

def record(path,row):
    with path.open('a',encoding='utf-8') as f:
        f.write(json.dumps(row)+'\n')

def hold(path, seconds):
    end=time.monotonic()+seconds
    while not path.exists():
        if time.monotonic()>end: raise TimeoutError(path.name)
        time.sleep(.02)

def register(out,reader,name,typ,ds,rs,example,result):
    handler={'name':name,'purpose':'isolated fixture','version':1,'messages':[{'message_type':typ,'params_schema':{'const':{}},'data_schema':ds,'result_schema':rs,'example':{'params':{},'data':example,'result':result}}]}
    send(out,{'frame_type':'send','seq':1,'targets':['kernel.registry'],'message_type':'RegisterHandlers','params':{'handlers':[handler]},'data':{}})
    while True:
        r=recv(reader)
        if r.get('seq')==1 and r.get('status') in TERMINAL:
            if r['status']!='completed': raise RuntimeError(f'registration failed: {r}')
            return

def main(root,role,n,size):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as inp, socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as out:
        for s,key in ((inp,'ATELIER_IPC_IN'),(out,'ATELIER_IPC_OUT')):
            s.settimeout(35);s.connect(os.environ[key])
        with inp.makefile('rb') as reader:
            if role=='slow':
                ds={'type':'object','required':['index','payload'],'properties':{'index':{'type':'integer'},'payload':{'type':'string'}},'additionalProperties':False}
                rs={'type':'object','required':['index','sha256'],'properties':{'index':{'type':'integer'},'sha256':{'type':'string'}},'additionalProperties':False}
                register(out,reader,'sink','Flood',ds,rs,{'index':0,'payload':'x'},{'index':0,'sha256':hashlib.sha256(b'x').hexdigest()})
                (root/'slow-paused').touch();hold(root/'slow-release',35)
                for _ in range(n):
                    r=recv(reader)
                    if r.get('frame_type')!='deliver' or r.get('target')!='slow.sink': raise RuntimeError('unexpected fixture frame')
                    data=r['data'];res={'index':data['index'],'sha256':hashlib.sha256(data['payload'].encode()).hexdigest()}
                    record(root/'slow-executions.jsonl',dict(res,message_id=r['message_id'],source=r['source_domain'],delivery=r['delivery']))
                    for status in ('received','started','completed'):
                        send(out,{'frame_type':'receipt','message_id':r['message_id'],'target':r['target'],'status':status,'data':res if status=='completed' else None})
                (root/'slow-done').touch()
            else:
                register(out,reader,'noop','Noop',{'const':{}},{'const':{}},{},{})
                errors=[]
                def drain():
                    try:
                        count=0
                        while count<n:
                            r=recv(reader);record(root/'flood-receipts.jsonl',r)
                            count+=int(r.get('status') in TERMINAL and 2<=r.get('seq',-1)<n+2)
                    except Exception as exc: errors.append(repr(exc))
                t=threading.Thread(target=drain,daemon=True);t.start()
                for i in range(n):
                    payload=(f'{i:08d}|'+'x'*size)[:size]
                    send(out,{'frame_type':'send','seq':i+2,'targets':['slow.sink'],'message_type':'Flood','delivery':'durable','params':{},'data':{'index':i,'payload':payload}})
                (root/'flood-submitted').touch();t.join(35)
                if t.is_alive() or errors: raise RuntimeError(f'drain failed: {errors}')
                (root/'flood-done').touch()
            hold(root/'fixture-close',60)

if __name__=='__main__':
    main(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
