"""Ordinary VFS write with a local, process-only file size limit (Linux)."""
import asyncio
import errno
import hashlib
import os
import resource
import signal
import sys
from atelier_sdk import AtelierDomain, DomainRequestError

sdk=AtelierDomain(sys.argv[1])
held=None
LIMIT=4096

def limited(action):
    before=resource.getrlimit(resource.RLIMIT_FSIZE)
    old=signal.getsignal(signal.SIGXFSZ)
    assert before[0]==resource.RLIM_INFINITY or before[0]>=LIMIT
    try:
        signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE,(LIMIT,before[1]))
        assert resource.getrlimit(resource.RLIMIT_FSIZE)[0]==LIMIT
        try:
            result={"ok":True,"return":action()}
        except OSError as exc:
            result={"ok":False,"errno":exc.errno,"type":type(exc).__name__}
        except DomainRequestError as exc:
            result={"ok":False,"status":exc.status,"data":exc.data}
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE,before)
        signal.signal(signal.SIGXFSZ,old)
    return {"attempt":result,"limit":LIMIT,"restored":resource.getrlimit(resource.RLIMIT_FSIZE)==before}

@sdk.handler("exercise",{"purpose":"Observe local staging write failure independently","version":1,"messages":[{
    "message_type":"Exercise","params_schema":{"const":{}},"data_schema":{"type":"object"},
    "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def exercise(msg):
    global held
    op=msg.data["op"]
    if op=="control":
        with open("vfs://control.bin","wb") as f:f.write(b"known committed neighbor")
        return {"ok":True}
    if op=="open":
        assert held is None
        held=open("vfs://pending.bin","wb")
        assert held.write(b"A"*1024)==1024
        held.flush()
        return {"flushed":os.fstat(held.fileno()).st_size}
    if op=="fail-write":
        assert held and not held.closed
        r=limited(lambda:held.write(b"B"*16384))
        r["stage_size"]=os.fstat(held.fileno()).st_size
        return r
    if op=="close":
        assert held and not held.closed
        r=limited(held.close)
        r["closed"]=held.closed
        return r
    if op=="read":
        try:
            meta=await sdk.get_object(msg.data["path"])
            with open("vfs://"+msg.data["path"],"rb") as f:data=f.read()
            return {"status":"completed","owner":meta["owner"],"size":meta["size"],
                    "sha256":hashlib.sha256(data).hexdigest()}
        except DomainRequestError as exc:
            return {"status":exc.status,"error":exc.data["error"]}
    if op=="recovered":
        with open("vfs://recovered.bin","wb") as f:f.write(b"new ordinary control")
        return {"ok":True}
    raise AssertionError(op)

async def start():
    sdk.enable_file_interception()

asyncio.run(sdk.run_async(on_start=start))
