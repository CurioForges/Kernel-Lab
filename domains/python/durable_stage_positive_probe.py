"""Observe normal receipt publication after the corresponding durable phase."""
import asyncio
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from atelier_sdk import AtelierDomain

role, directory = sys.argv[1:]
root = Path(directory)
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": "Isolated admission witness", "version": 1, "messages": [
        {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
         "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]}


def record(name, data):
    with (root / (name + ".jsonl")).open("a", encoding="utf-8") as f:
        f.write(json.dumps(data) + "\n")
        f.flush()
        os.fsync(f.fileno())


def admission(mid):
    with closing(sqlite3.connect((root / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        live = conn.execute("SELECT logical_id,message_id,seq,source_domain,target,policy,status FROM messages "
                            "WHERE message_id=?", (mid,)).fetchall()
        outbox = conn.execute("SELECT delivery_id,frame FROM kernel_outbox WHERE delivery_id=?", (mid,)).fetchall()
        audit = conn.execute("SELECT status FROM audit WHERE message_id=?", (mid,)).fetchall()
        conn.rollback()
    return {"live": live, "outbox": outbox, "audit": audit}


if role == "target":
    class HoldStarted:
        def __init__(self, pipe):
            self.pipe = pipe

        def write(self, raw):
            frame = json.loads(raw)
            if frame.get("frame_type") == "receipt" and frame.get("target") == "target.work" and frame.get("status") == "started":
                # The SDK authored this normal receipt; do not write any bytes
                # of it until the independent Received snapshot is observed.
                record("started-held", {"id": frame["message_id"], "status": frame["status"]})
                deadline = time.monotonic() + 10
                while not (root / "release-started").exists():
                    if time.monotonic() > deadline:
                        raise RuntimeError("fixture release failed")
                    time.sleep(.005)
                count = self.pipe.write(raw)
                assert count == len(raw)
                record("started-written", {"id": frame["message_id"], "bytes": count})
                return count
            return self.pipe.write(raw)

        def __getattr__(self, name):
            return getattr(self.pipe, name)

    domain._write_pipe = HoldStarted(domain._write_pipe)
    @domain.handler("work", contract("Work"))
    async def work(msg):
        mid = msg.message_id
        record("target-entry", {"id": mid, "snapshot": admission(mid)})
        for _ in range(2000):
            if (root / "release-admission").exists():
                break
            await asyncio.sleep(.005)
        else:
            raise RuntimeError("lab gate not released")
        record("effect", {"id": mid})
        return {"marker": "admission-control"}
else:
    @domain.on_receipt
    def observe(receipt):
        if receipt.get("target") == "target.work":
            row = {k: receipt.get(k) for k in ("message_id", "logical_id", "seq", "status", "target", "data")}
            if receipt["status"] in ("received", "started"):
                row["snapshot"] = admission(receipt["message_id"])
            record("source-receipt", row)

    @domain.handler("drive", contract("Drive"))
    async def drive(msg):
        mid = await domain.send("target.work", "Work", {}, {}, timeout=6)
        record("submitted", {"id": mid})
        return {"id": mid, "result": await domain.wait_result(mid, timeout=10)}


asyncio.run(domain.run_async())