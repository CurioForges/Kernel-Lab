"""Bounded synthetic log payloads; collapse SDK readback into hashes before returning."""
import asyncio
import hashlib
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

role = sys.argv[1]
domain = AtelierDomain(role)
PREFIX = "lab-log-budget-"


def contract(kind):
    return {"purpose": "QueryLogs byte-budget witness", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


@domain.handler("emit", contract("Emit"))
async def emit(_msg):
    for n in range(3):
        domain.logger.info(f"{PREFIX}page-{n}:" + chr(97 + n) * (750 * 1024))
    domain.logger.info(f"{PREFIX}single:" + "z" * (2 * 1024 * 1024))
    return {"written_to_sdk": 4}


@domain.handler("query", contract("Query"))
async def query(msg):
    suffix = msg.data["suffix"]
    before = msg.data.get("before_id")
    params = {"keyword": PREFIX + suffix, "limit": 3}
    if before is not None:
        params["before_id"] = before
    try:
        page = await domain.query_logs(**params)
    except DomainRequestError as error:
        return {"status": error.status, "data": error.data}
    return {"status": "completed", "more": page["has_more"], "next": page["next_before_id"], "rows": [
        {"id": row["id"], "length": len(row["message"].encode("utf-8")),
         "sha256": hashlib.sha256(row["message"].encode("utf-8")).hexdigest()} for row in page["logs"]]}


asyncio.run(domain.run_async())
