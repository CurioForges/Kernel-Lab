"""Persistent loopback fixture exposing accepted socket identity and generation."""
import asyncio
import json
import os
import struct
import sys
from uuid import uuid4
from pathlib import Path

from atelier_sdk import AtelierDomain

role = sys.argv[1]
domain = AtelierDomain(role)
servers = []
generation = sys.argv[2]


def contract(kind):
    return {"purpose": "Lab managed port topology", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


if role == "inspector":
    @domain.handler("topology", contract("Topology"))
    async def topology(msg):
        reply = await domain.request("kernel.runtime", "QueryDomainAssembly", {"domain": msg.data["domain"]}, {})
        return reply["data"]["domain"]


else:
    @domain.handler("health", contract("Health"))
    async def health(_msg):
        return {"domain": role}



def handle(name):
    async def serve(reader, writer):
        connection = uuid4().hex
        try:
            while True:
                size = struct.unpack("!H", await reader.readexactly(2))[0]
                if size > 4096:
                    return
                body = await reader.readexactly(size)
                if generation == "gated" and body == b"lab-hold-single-response":
                    Path("held-tcp-request").touch(exist_ok=False)
                    for _ in range(800):
                        if Path("release-tcp-response").exists():
                            break
                        await asyncio.sleep(.01)
                    else:
                        raise RuntimeError("Lab TCP response gate was not released")
                host, port = writer.get_extra_info("sockname")
                header = json.dumps({"binding": name, "host": host, "port": port,
                                     "generation": generation, "connection": connection}).encode("ascii")
                writer.write(struct.pack("!H", len(header)) + header + body)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass
    return serve


async def start():
    if role != "inspector":
        assert set(domain.bindings) == {"primary", "secondary"}
        for name, endpoint in domain.bindings.items():
            assert endpoint["host"] == "127.0.0.1"
            servers.append(await asyncio.start_server(handle(name), endpoint["host"], endpoint["port"]))
        if generation == "new":
            pending = Path("backend-bound.tmp")
            pending.write_text(json.dumps(domain.bindings), encoding="utf8")
            pending.replace("backend-bound.json")
            for _ in range(900):
                if Path("exit-before-ready").exists():
                    os._exit(73)
                if Path("release-ready").exists():
                    break
                await asyncio.sleep(.01)
            else:
                raise RuntimeError("Lab Ready gate not released")


async def close():
    for server in servers:
        server.close()
        await server.wait_closed()


asyncio.run(domain.run_async(on_start=start, on_close=close))
