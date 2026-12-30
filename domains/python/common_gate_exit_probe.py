"""Two ordinary SDK domains self-exit only after the common lab gate."""
import asyncio
import os
from pathlib import Path
import sys
from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
root = Path.cwd()


def contract(kind):
    return {"purpose": kind, "version": 1, "messages": [{"message_type": kind,
            "params_schema": {"const": {}}, "data_schema": {"const": {}},
            "result_schema": {"const": {}}, "example": {"params": {}, "data": {}, "result": {}}}]}


async def armed_exit(msg):
    marker = root / (role + ".armed.tmp")
    marker.write_text(msg.message_id, encoding="utf-8")
    marker.replace(root / (role + ".armed"))
    until = asyncio.get_running_loop().time() + 25
    while not (root / "exit-both").exists():
        if asyncio.get_running_loop().time() > until:
            raise TimeoutError("lab gate did not open")
        await asyncio.sleep(.005)
    os._exit(17)


if role == "source":
    @domain.handler("begin", contract("Begin"))
    async def begin(msg):
        await domain.send("target.finish", "Finish", {}, {})
        await armed_exit(msg)
else:
    @domain.handler("finish", contract("Finish"))
    async def finish(msg):
        await armed_exit(msg)

asyncio.run(domain.run_async())
