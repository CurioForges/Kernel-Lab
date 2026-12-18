"""Public SDK log subscriber and controlled producers for an isolated Lab."""
import asyncio
import json
import sys
import time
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

    @domain.handler("emitpair", contract("EmitPair"))
    async def emit_pair(_msg):
        async def call_producer(name):
            mid = await domain.send(name + ".emit", "Emit", {}, {}, timeout=10)
            return await domain.wait_result(mid, timeout=12)

        receipts = await asyncio.gather(*(call_producer(name) for name in ("logalpha", "logbeta")))
        return {"receipts": receipts}

    async def start():
        await domain.subscribe_logs()
        (root / "listener-subscribed").touch(exist_ok=False)

else:
    async def rendezvous(label):
        (root / (role + "-" + label)).touch(exist_ok=False)
        other = "logbeta" if role == "logalpha" else "logalpha"
        expires = time.monotonic() + 6
        while not (root / (other + "-" + label)).is_file():
            if time.monotonic() >= expires:
                raise RuntimeError("two-domain log barrier timed out: " + label)
            await asyncio.sleep(.01)

    @domain.handler("emit", contract("Emit"))
    async def emit(_msg):
        gated = (root / "require-log-overlap").is_file()
        began = time.monotonic_ns()
        if gated:
            await rendezvous("emit-entered")
        base = prefix + role + "-"
        domain.logger.info(base + "normal", phase="test-phase")
        domain.logger.info(base + "console", console_only=True)
        domain.logger.info(base + "ephemeral", ephemeral=True, key="work", frac=.5)
        print(base + "stdout", flush=True)
        print(base + "stderr", file=sys.stderr, flush=True)
        domain.logger.info(base + "final")
        if gated:
            await rendezvous("emit-complete")
            (root / (role + "-log-window.json")).write_text(
                json.dumps([began, time.monotonic_ns()]), encoding="utf-8")
        return {"producer": role}

    async def start():
        pass


asyncio.run(domain.run_async(on_start=start))
