"""Observe two actual independent SDK admissions with one retained orphan."""
import asyncio
import json
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("source")
root = Path.cwd()
writes = []
receipts = []

def publish(label, data):
    p = root / (label + ".json")
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf8")
    tmp.replace(p)

class CountWrites:
    def __init__(self, pipe):
        self.pipe = pipe
    def write(self, data):
        # Observe the actual normal SDK write, forwarding the same bytes unchanged.
        frame = json.loads(data)
        n = self.pipe.write(data)
        if frame.get("frame_type") == "send" and frame.get("targets") == ["worker0.echo"]:
            assert n == len(data)
            row = {"seq": frame["seq"], "label": frame["data"]["id"]}
            writes.append(row)
            publish("wire", writes)
        return n
    def __getattr__(self, name):
        return getattr(self.pipe, name)

domain._write_pipe = CountWrites(domain._write_pipe)

@domain.on_receipt
def observe(row):
    if row.get("target") == "worker0.echo":
        receipts.append({k: row.get(k) for k in ("seq","message_id","logical_id","status","data")})
        publish("receipts", receipts)

@domain.handler("ready", {"purpose":"Normal SDK ready","version":1,"messages":[
    {"message_type":"Ready","params_schema":{"const":{}},"data_schema":{"const":{}},
     "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def ready(_):
    return {"ready": True}

async def gate(label):
    async with asyncio.timeout(12):
        while not (root / label).exists():
            await asyncio.sleep(.01)

async def drive():
    await gate("go-overlap")
    old=asyncio.create_task(domain.send("worker0.echo","Echo",{},{"id":"old-orphan","mode":"echo"},timeout=6))
    async with asyncio.timeout(3):
        while len(writes)!=1:
            await asyncio.sleep(.005)
    assert not old.done() and not receipts
    assert domain.stats()["pending"]==1 and domain.stats()["orphans"]==0
    old.cancel()
    try:
        await old
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError("old send did not cancel its local wait")
    assert domain.stats()["pending"]==0 and domain.stats()["orphans"]==1
    new=asyncio.create_task(domain.send("worker0.echo","Echo",{},{"id":"new-active","mode":"echo"},timeout=8))
    async with asyncio.timeout(3):
        while len(writes)!=2:
            await asyncio.sleep(.005)
    stats=domain.stats()
    assert not new.done() and not receipts
    assert (stats["pending"],stats["orphans"],stats["results"])==(1,1,0)
    assert writes[0]["seq"]!=writes[1]["seq"]
    publish("overlap",{"writes":writes,"receipts":receipts,"stats":stats})
    new_id=await new
    async with asyncio.timeout(12):
        while len(receipts)<8:
            await asyncio.sleep(.01)
    matched={}
    for w in writes:
        items=[r for r in receipts if r["seq"]==w["seq"]]
        assert [r["status"] for r in items]==["sent","received","started","completed"]
        assert len({r["message_id"] for r in items})==1
        mid=items[-1]["message_id"]
        assert items[-1]["data"]["id"]==w["label"]
        matched[w["label"]]=mid
    assert matched["new-active"]==new_id and matched["old-orphan"]!=new_id
    new_result=await domain.wait_result(new_id,timeout=2)
    old_result=await domain.wait_result(matched["old-orphan"],timeout=2)
    assert new_result["data"]["id"]=="new-active" and old_result["data"]["id"]=="old-orphan"
    final=domain.stats()
    assert (final["pending"],final["orphans"],final["results"])==(0,0,0)
    assert final["dropped_orphan_receipts"]==final["unmatched_receipts"]==0
    publish("done",{"writes":writes,"receipts":receipts,"matched":matched,"results":{"old":old_result,"new":new_result},"stats":final})

async def start():
    asyncio.create_task(drive())

asyncio.run(domain.run_async(on_start=start))
