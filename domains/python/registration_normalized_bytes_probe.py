"""Public ordinary registration with exact UTF-8 compact JSON byte boundaries."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain, DomainRequestError
from registration_limits_probe import driver, handler, message

role=sys.argv[1]
domain=AtelierDomain(role)
contract=driver()
contract.pop("name")

@domain.handler("check",contract)
async def check(msg):
    label=msg.data["label"]
    n=msg.data["bytes"]
    entry=message("Probe")
    entry["data_schema"]={"type":"string"}
    entry["example"]["data"]=""
    batch=[driver(),handler("boundary",[entry])]
    def encode(value):
        return json.dumps(value,separators=(",",":"),ensure_ascii=False,sort_keys=True).encode("utf-8")
    remaining=n-len(encode(batch))
    if label.startswith("multi"):
        entry["example"]["data"]="\u754c"*(remaining//3)+"x"*(remaining%3)
    else:
        entry["example"]["data"]="x"*remaining
    raw=encode(batch)
    assert len(raw)==n
    Path(label+".json").write_bytes(raw)
    try:
        reply=await domain.request("kernel.registry","RegisterHandlers",{"handlers":batch},timeout=10)
    except DomainRequestError as exc:
        reply={"status":exc.status,"data":exc.data,"message_id":exc.message_id}
    return {"label":label,"normalized_bytes":len(raw),"normalized_chars":len(raw.decode("utf-8")),
            "sha256":hashlib.sha256(raw).hexdigest(),"receipt":reply}

asyncio.run(domain.run_async())

