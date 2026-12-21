"""Count successful real SDK send writes while a waiter on a known ID is cancelled."""
import asyncio
import json
from pathlib import Path

from atelier_sdk import AtelierDomain

root = Path.cwd()
domain = AtelierDomain("source")


class CountWrites:
    def __init__(self, pipe):
        self.pipe = pipe

    def write(self, data):
        frame = json.loads(data)
        sent = self.pipe.write(data)
        if frame.get("frame_type") == "send" and "target.finish" in frame["targets"]:
            assert sent == len(data)
            with (root / "sdk-wire-count.jsonl").open("a", encoding="utf-8") as file:
                file.write(json.dumps({"seq": frame["seq"]}) + "\n")
        return sent

    def __getattr__(self, name):
        return getattr(self.pipe, name)


domain._write_pipe = CountWrites(domain._write_pipe)
receipts = []


@domain.on_receipt
def receipt(row):
    if row.get("target") == "target.finish":
        receipts.append({"id": row["message_id"], "status": row["status"], "data": row.get("data")})


@domain.handler("once", {"purpose": "Local wait cancellation", "version": 1, "messages": [{
    "message_type": "Once", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def once(_msg):
    mid = await domain.send("target.finish", "Finish", {}, {}, timeout=10)
    started = asyncio.Event()

    async def wait():
        started.set()
        return await domain.wait_result(mid, timeout=10)

    async with asyncio.timeout(12):
        while [r["status"] for r in receipts] != ["sent", "received", "started"]:
            await asyncio.sleep(.01)
        pending = asyncio.create_task(wait())
        await started.wait()
        assert not pending.done()
        pending.cancel()
        try:
            await pending
        except asyncio.CancelledError:
            pass
        else:
            raise AssertionError("a pending local wait returned a terminal")
        stopped = root / "wait-stopped.json"
        draft = stopped.with_suffix(".tmp")
        draft.write_text(json.dumps({"id": mid, "local": "cancelled", "receipts": receipts}), encoding="utf-8")
        draft.replace(stopped)
        while len(receipts) < 4:
            await asyncio.sleep(.01)
        assert [r["status"] for r in receipts] == ["sent", "received", "started", "completed"]
        assert {r["id"] for r in receipts} == {mid}
        assert receipts[-1]["data"] == {"effect": "done"}
        return {"id": mid, "receipts": list(receipts), "wait": "cancelled"}


asyncio.run(domain.run_async())

