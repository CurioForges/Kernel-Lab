"""One disposable domain exits itself once after an explicit Lab-only marker."""
import asyncio
import os
from pathlib import Path
from atelier_sdk import AtelierDomain

domain = AtelierDomain("flaky")


@domain.handler("health", {"purpose": "Independent synthetic process identity", "version": 1, "messages": [{
    "message_type": "Health", "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
}]})
async def health(_msg):
    return {"pid": os.getpid(), "after_exit": Path("flaky-exited").exists()}


async def wait_to_exit():
    for _ in range(1500):
        if Path("flaky-exited").exists():
            return
        if Path("flaky-arm-exit").exists():
            Path("flaky-exited").write_text(str(os.getpid()))
            os._exit(71)
        await asyncio.sleep(.02)


async def start():
    asyncio.create_task(wait_to_exit())


asyncio.run(domain.run_async(on_start=start))
