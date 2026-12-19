"""Two rolling producer generations, independently gated before retirement."""
import asyncio
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

gen = sys.argv[1]
root = Path.cwd()
domain = AtelierDomain("worker")
key = "roll-shared" if sys.argv[2:] == ["same-key"] else "roll-" + gen


@domain.handler(gen, {"purpose": "Lab generation progress", "version": 1, "messages": [{
    "message_type": "Emit", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def emit(_msg):
    domain.logger.info("lab-progress-roll-" + gen, ephemeral=True, key=key,
                       state="running", frac=.25)
    return {"generation": gen}


async def start():
    if gen == "new":
        domain.logger.info("lab-progress-roll-new", ephemeral=True, key=key, state="running", frac=.25)
        for _ in range(3000):
            if (root / "activate-candidate").exists():
                break
            await asyncio.sleep(.005)
        else:
            raise RuntimeError("release-retiring gate timed out")


asyncio.run(domain.run_async(on_start=start))
