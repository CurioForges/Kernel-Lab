"""Emit a synthetic terminal receipt immediately before process exit or local IPC EOF."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from atelier_sdk import AtelierDomain

role, behavior = sys.argv[1:]
domain = AtelierDomain(role)


@domain.handler("finish", {"purpose": "Lab terminal-frame drain", "version": 1, "messages": [{
    "message_type": "Finish", "params_schema": {"const": {}}, "data_schema": {"type": "object"},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def finish(msg):
    mode = msg.data["mode"]
    with Path(role + "-entries.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"mode": mode, "id": msg.message_id, "pid": os.getpid()}) + "\n")
        out.flush()
        os.fsync(out.fileno())
    if mode == "held":
        await asyncio.sleep(60)
        raise RuntimeError("fixture gate did not end the process")
    terminal = {"proof": "tail-" + role, "payload": "z" * 4096}
    domain.report_receipt(msg.message_id, msg.target, "completed", terminal)
    if behavior == "eof":
        # Fault injection only: close this synthetic domain's own output stream;
        # its process has not exited and is deliberately kept alive below.
        domain._write_pipe.close()
        Path(role + "-closed-output").write_text(str(os.getpid()))
    domain.shutdown()  # Suppresses the SDK's automatic second completion attempt.
    return terminal


asyncio.run(domain.run_async())
if behavior == "eof":
    time.sleep(60)
