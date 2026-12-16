"""Emit short logs and return compact observations of actual SDK QueryLogs pages."""
import asyncio
import json
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain(sys.argv[1])
PREFIX = "lab-row-boundary-"
COUNT = 2003


def contract(kind):
    return {"purpose": "QueryLogs row-boundary witness", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


@domain.handler("emit", contract("Emit"))
async def emit(_msg):
    for i in range(COUNT):
        domain.logger.info(f"{PREFIX}{i:04d}")
    return {"emitted": COUNT}


@domain.handler("query", contract("Query"))
async def read(msg):
    try:
        page = await domain.query_logs(keyword=PREFIX, **msg.data)
    except DomainRequestError as error:
        return {"status": error.status, "error": error.data}
    return {"status": "completed", "ids": [row["id"] for row in page["logs"]],
            "total": page["total"], "more": page["has_more"], "next": page["next_before_id"],
            "page_bytes": len(json.dumps(page, ensure_ascii=False, separators=(",", ":")).encode("utf8"))}


asyncio.run(domain.run_async())
