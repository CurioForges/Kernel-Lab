"""Observe normal SDK writes and local wait decisions without changing transport."""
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
    for label in ("timeout", "cancel"):
        await gate("go-" + label)
        prior = len(receipts)
        before = domain.stats()
        task = asyncio.create_task(domain.send("worker0.echo", "Echo", {},
                    {"id":"pre-id-" + label,"mode":"echo"},
                    timeout=.4 if label == "timeout" else 6))
        async with asyncio.timeout(3):
            while not any(x["label"] == "pre-id-" + label for x in writes):
                await asyncio.sleep(.005)
        seq = writes[-1]["seq"]
        assert not task.done() and len(receipts) == prior
        if label == "cancel":
            task.cancel()
        try:
            await task
        except (asyncio.TimeoutError, asyncio.CancelledError) as err:
            assert isinstance(err, asyncio.TimeoutError if label == "timeout" else asyncio.CancelledError)
        else:
            raise AssertionError("local wait returned instead of stopping")
        assert len(receipts) == prior
        after = domain.stats()
        assert after["pending"] == 0 and after["orphans"] == before["orphans"] + 1
        assert after["results"] == before["results"] == 0
        publish("stopped-" + label, {"seq":seq,"decision":label,"receipt_count":0,
                                    "before":before,"after":after,"writes":list(writes)})
        async with asyncio.timeout(12):
            while len(receipts) < prior + 4:
                await asyncio.sleep(.01)
        observed = receipts[prior:]
        assert [r["status"] for r in observed] == ["sent","received","started","completed"]
        assert {r["seq"] for r in observed} == {seq}
        mid = observed[-1]["message_id"]
        result = await domain.wait_result(mid, timeout=2)
        assert result["data"] == observed[-1]["data"]
        assert domain.stats()["orphans"] == domain.stats()["results"] == 0
        publish("finished-" + label, {"seq":seq,"result":result,"receipts":observed,"stats":domain.stats()})
    publish("done", {"writes":writes,"receipts":receipts})

async def start():
    asyncio.create_task(drive())

asyncio.run(domain.run_async(on_start=start))
