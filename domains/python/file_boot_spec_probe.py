"""SDK process started from an isolated file boot specification."""
import asyncio
import json
import os
from pathlib import Path
import sys

from atelier_sdk import AtelierDomain

name, directory, *arguments = sys.argv[1:]
root = Path(directory)
pid = os.getpid()
marker = root / (name + "-startup.json")
temporary = marker.with_suffix(".tmp")
temporary.write_text(json.dumps({"name": name, "pid": pid, "command": sys.executable,
                                 "working_dir": os.getcwd(), "argv": sys.argv,
                                 "env": os.environ.get("LAB_BOOT_MARKER")}), encoding="utf-8")
temporary.replace(marker)
domain = AtelierDomain(name)


@domain.handler("inspect", {"purpose": "Report this fixture and its public runtime route",
    "version": 1, "messages": [{"message_type": "Inspect", "params_schema": {"const": {}},
    "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {}, "result": {}}}]})
async def inspect(msg):
    runtime = await domain.query_runtime(domain=name)
    routes = [{k: row[k] for k in ("domain_id", "instance_id", "status")}
              for row in runtime["domains"]]
    row = {"name": name, "pid": pid, "tag": msg.data["tag"], "message_id": msg.message_id}
    with (root / (name + "-executions.jsonl")).open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")
    return {**row, "routes": routes}


async def main():
    async def deadline_or_release():
        for _ in range(1800):
            if (root / "fixture-release").exists():
                return
            await asyncio.sleep(.05)

    tasks = {asyncio.create_task(domain.run_async()), asyncio.create_task(deadline_or_release())}
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    for task in done:
        task.result()


asyncio.run(main())
