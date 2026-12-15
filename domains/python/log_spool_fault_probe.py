"""Fire one strictly synthetic SDK log per test invocation."""
import asyncio
import sys

from atelier_sdk import AtelierDomain

domain = AtelierDomain("logfault")


@domain.handler("emit", {"purpose": "Exercise the Lab log journal", "version": 1, "messages": [{
    "message_type": "Emit", "params_schema": {"const": {}},
    "data_schema": {"type": "object", "required": ["point"], "additionalProperties": False,
                    "properties": {"point": {"enum": ["cursor", "cleanup"]}}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {"point": "cursor"}, "result": {}},
}]})
async def emit(msg):
    point = msg.data["point"]
    domain.logger.info("lab-spool-fault-" + point)
    return {"point": point}


asyncio.run(domain.run_async())
