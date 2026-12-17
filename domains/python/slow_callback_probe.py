"""A synchronous log callback pauses at a test-owned file gate."""
import asyncio
from pathlib import Path
import sys
import time

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
prefix = "lab-slow-callback-"
entries = []


def contract(kind):
    return {"purpose": "Lab callback observation and control", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


def retain(callback, row):
    if row.get("source_domain") != "producer" or not row.get("message", "").startswith(prefix):
        return None
    token = row["message"].removeprefix(prefix)
    entries.append([callback, token, row])
    return token


if role == "producer":
    @domain.handler("emit", contract("Emit"))
    async def emit(msg):
        domain.logger.info(prefix + msg.data["token"])
        return {"token": msg.data["token"]}

else:
    @domain.on_log
    def first(row):
        token = retain("first", row)
        if role == "subject" and token == "slow":
            Path("slow-entered").touch()
            limit = time.monotonic() + 20
            while not Path("slow-release").is_file():
                if time.monotonic() >= limit:
                    entries.append(["expired", token, row])
                    return
                time.sleep(0.01)
            entries.append(["finished", token, row])

    @domain.on_log
    def second(row):
        retain("second", row)

    @domain.handler("state", contract("State"))
    async def state(msg):
        command = msg.data.get("command", "read")
        if command == "cancel":
            await domain.unsubscribe_logs()
        elif command == "subscribe":
            await domain.subscribe_logs()
        elif command != "read":
            raise ValueError(command)
        return {"entries": entries.copy(), "command": command}


async def start():
    if role != "producer":
        await domain.subscribe_logs()


asyncio.run(domain.run_async(on_start=start))
