"""Generate structured-looking and malformed text on stdout/stderr, never on IPC."""
import asyncio
import json
import sys
from atelier_sdk import AtelierDomain

domain = AtelierDomain("noisy")


@domain.handler("write", {"purpose": "Log versus business transport witness", "version": 1, "messages": [{
    "message_type": "Write", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def write(_msg):
    for stream, label in ((sys.stdout.buffer, "out"), (sys.stderr.buffer, "err")):
        for i in range(120):
            obj = {"marker": f"lab-stdio-{label}-{i:03d}"}
            if i % 2:
                obj["frame_type"] = "send"
                obj["targets"] = ["worker0.echo"]
                obj["message_type"] = "Echo"
                obj["params"] = {}
                obj["data"] = {"id": f"not-a-request-{label}-{i}", "mode": "echo"}
            stream.write(json.dumps(obj).encode("utf-8") + b"\n")
        stream.write(f"lab-stdio-{label}-malformed: {{".encode() + b"\xff\n")
        stream.write(f"lab-stdio-{label}-end\n".encode())
        stream.flush()
    return {"lines": 244}


asyncio.run(domain.run_async())
