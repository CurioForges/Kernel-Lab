"""Owner-local VFS overwrite and explicit archive retry."""
import asyncio
import sys
from atelier_sdk import AtelierDomain, DomainRequestError

role=sys.argv[1]
domain=AtelierDomain(role)
name="shared.bin"
contract={"purpose":"Owner-local overwrite rename failure","version":1,"messages":[{
    "message_type":"OwnerObject","params_schema":{"const":{}},"data_schema":{"type":"object"},
    "result_schema":{"type":"object"},"example":{"params":{},"data":{"op":"put"},"result":{}}}]}

@domain.handler("exercise",contract)
async def exercise(msg):
    op=msg.data["op"]
    if op in ("put","overwrite","neighbor"):
        destination="neighbor.bin" if op=="neighbor" else name
        payload={"put":b"original bytes","overwrite":b"replacement data","neighbor":b"neighbor untouched"}[op]
        try:
            with open("vfs://"+destination,"wb") as stream:
                assert stream.write(payload)==len(payload)
        except DomainRequestError as exc:
            return {"status":exc.status,"data":exc.data,"message_id":exc.message_id}
        return {"written":len(payload)}
    if op=="retry":
        result=await domain.put_object(name)
        return {k:result[k] for k in ("physical_path","owner","virtual_path","size")}
    assert op in ("read","read-neighbor")
    destination="neighbor.bin" if op=="read-neighbor" else name
    meta=await domain.get_object(destination)
    with open("vfs://"+destination,"rb") as stream:
        return {"owner":meta["owner"],"path":destination,"content":stream.read().decode("ascii")}

async def start():
    domain.enable_file_interception()

asyncio.run(domain.run_async(on_start=start))
