"""Ordinary application diagnostics with final lines lacking a newline."""
import asyncio
import os
from pathlib import Path
import json
import sys
from atelier_sdk import AtelierDomain

root = Path(sys.argv[1])
domain = AtelierDomain("eoflogger")
done = False
contract = {"purpose": "Emit final line fragments to owned diagnostic streams", "version": 1,
            "messages": [{"message_type": "Emit", "params_schema": {"const": {}},
                          "data_schema": {"const": {}}, "result_schema": {"type": "object"},
                          "example": {"params": {}, "data": {}, "result": {"closed": ["stdout", "stderr"]}}}]}

@domain.handler("emit", contract)
async def emit(msg):
    global done
    if done:
        raise RuntimeError("fixture emit already completed")
    done = True
    closed = []
    for label, fd in (("stdout", 1), ("stderr", 2)):
        body = ("lab-eof-" + label + "-complete\nlab-eof-" + label + "-tail").encode()
        assert os.write(fd, body) == len(body)
        os.close(fd)  # close only this fixture's diagnostic stream, not SDK transport
        closed.append({"stream": label, "bytes": len(body), "body_hex": body.hex(), "closed": True})
    (root / "diagnostic-stream-close.json").write_text(json.dumps(closed), encoding="utf-8")
    return {"closed": [x["stream"] for x in closed]}

asyncio.run(domain.run_async())
