"""Emit progress and return a deliberately independent business verdict."""
import asyncio
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainExecutionFailed

root = Path(sys.argv[1])
domain = AtelierDomain("worker")
MODES = ("completed_then_rejected", "failed_then_completed")


async def gate(name):
    for _ in range(1600):
        if (root / name).exists():
            return
        await asyncio.sleep(.01)
    raise RuntimeError("progress/outcome fixture gate timed out")


@domain.handler("run", {"purpose": "Isolated progress and business result", "version": 1, "messages": [{
    "message_type": "Run", "params_schema": {"const": {}},
    "data_schema": {"enum": [{"mode": x} for x in MODES]},
    "result_schema": {"const": {"fixture": "success"}},
    "example": {"params": {}, "data": {"mode": MODES[0]}, "result": {"fixture": "success"}},
}]})
async def run(msg):
    mode = msg.data["mode"]
    (root / (mode + "-id")).write_text(msg.message_id, encoding="ascii")
    prefix = "lab-progress-result-" + mode
    domain.logger.info(prefix + "-running", ephemeral=True, key=mode, frac=.125, waiting=True)
    await gate(mode + "-terminal")
    terminal = "completed" if mode == MODES[0] else "failed"
    domain.logger.info(prefix + "-terminal", ephemeral=True, key=mode, frac=.75, state=terminal)
    await gate(mode + "-business")
    if mode == MODES[0]:
        raise DomainExecutionFailed({"fixture": "rejected"})
    return {"fixture": "success"}


asyncio.run(domain.run_async())
