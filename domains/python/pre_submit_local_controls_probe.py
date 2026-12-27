"""Cancel or expire a caller-owned send coroutine before its first execution step."""
import asyncio
import json
from atelier_sdk import AtelierDomain

domain = AtelierDomain("source")
writes = []
receipts = []

class ObserveWrites:
    def __init__(self, pipe):
        self.pipe = pipe
    def write(self, data):
        frame = json.loads(data)
        n = self.pipe.write(data)
        if frame.get("frame_type") == "send" and frame.get("targets") == ["worker0.echo"]:
            assert n == len(data)
            writes.append({"seq":frame["seq"],"label":frame["data"]["id"]})
        return n
    def __getattr__(self,name):
        return getattr(self.pipe,name)

# Only counts ordinary actual writes; does not modify frames or simulate transport.
domain._write_pipe = ObserveWrites(domain._write_pipe)

@domain.on_receipt
def observed(row):
    if row.get("target") == "worker0.echo":
        receipts.append(dict(row))

@domain.handler("drive",{"purpose":"Test caller scheduling before SDK submission","version":1,"messages":[{
    "message_type":"Drive","params_schema":{"const":{}},"data_schema":{"const":{}},
    "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
async def drive(_msg):
    def submit(label):
        return domain.send("worker0.echo","Echo",{},{"id":label,"mode":"echo"},timeout=5)
    def local():
        return {k:domain.stats()[k] for k in ("pending","results","orphans")}
    before=local()
    assert before=={"pending":0,"results":0,"orphans":0} and not writes and not receipts
    try:
        await asyncio.wait_for(submit("never-timeout"),timeout=0)
    except TimeoutError:
        timeout=True
    else:
        raise AssertionError("zero caller deadline must expire before send starts")
    assert local()==before and not writes and not receipts
    task=asyncio.create_task(submit("never-cancel"))
    assert task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        cancel=True
    else:
        raise AssertionError("caller cancellation must prevent send start")
    assert local()==before and not writes and not receipts
    mid=await submit("actual-control")
    result=await domain.wait_result(mid,timeout=5)
    assert result["status"]=="completed" and result["data"]["id"]=="actual-control"
    assert [r["status"] for r in receipts]==["sent","received","started","completed"]
    assert len(writes)==1 and writes[0]["label"]=="actual-control"
    assert local()==before
    return {"timeout":timeout,"cancel":cancel,"slots_before":before,"slots_after":local(),"writes":writes,"receipts":receipts,"control":result}

asyncio.run(domain.run_async())
