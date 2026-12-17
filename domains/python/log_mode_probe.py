"""Public SDK log subscriber and controlled producers for an isolated Lab."""
import asyncio
import json
import sys
from pathlib import Path

from atelier_sdk import AtelierDomain

role, folder = sys.argv[1:]
root = Path(folder)
domain = AtelierDomain(role)
prefix = "lab-mode-check-"


def contract(kind):
    return {"purpose": "Lab log mode evidence", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"} if kind == "History" else {"const": {}},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


if role == "listener":
    @domain.on_log
    def observe(row):
        if row.get("message", "").startswith(prefix):
            with (root / "live-logs.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps(row) + "\n")

    @domain.handler("history", contract("History"))
    async def history(msg):
        return await domain.query_logs(**{"keyword": prefix, "limit": 100, **msg.data})

    async def start():
        await domain.subscribe_logs()
        (root / "listener-subscribed").touch(exist_ok=False)

else:
    @domain.handler("emit", contract("Emit"))
    async def emit(_msg):
        base = prefix + role + "-"
        domain.logger.info(base + "normal", phase="test-phase")
        domain.logger.info(base + "console", console_only=True)
        domain.logger.info(base + "ephemeral", ephemeral=True, key="work", frac=.5)
        print(base + "stdout", flush=True)
        print(base + "stderr", file=sys.stderr, flush=True)
        domain.logger.info(base + "final")
        return {"producer": role}

    async def start():
        pass


asyncio.run(domain.run_async(on_start=start))
