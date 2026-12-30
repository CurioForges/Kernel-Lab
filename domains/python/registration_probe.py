"""Public Python SDK contracts and negative registration batches for a synthetic domain."""
import asyncio
import sys

from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain(sys.argv[1])


def message(kind):
    return {"message_type": kind, "params_schema": {"const": {}},
            "data_schema": {"const": {}}, "result_schema": {"const": {"value": kind}},
            "example": {"params": {}, "data": {}, "result": {"value": kind}}}


def contract(version, *kinds):
    return {"purpose": "Kernel Lab synthetic contract", "version": version,
            "messages": [message(kind) for kind in kinds]}


@domain.handler("primary", contract(2, "First", "Second"))
async def primary(msg):
    return {"value": msg.message_type}


@domain.handler("aux", contract(1, "Aux"))
async def aux(msg):
    return {"value": msg.message_type}


@domain.handler("reject_batches", {"purpose": "Observe actual registry refusals",
    "version": 1, "messages": [{"message_type": "RejectBatches", "params_schema": {"const": {}},
    "data_schema": {"const": {}}, "result_schema": {"type": "object", "required": ["rejections"]},
    "example": {"params": {}, "data": {}, "result": {"rejections": {}}}}]})
async def reject_batches(_msg):
    def candidate(name, *kinds):
        return {"name": name, **contract(1, *kinds)}

    cases = {
        "duplicate_name": candidate("new_ok", "Bad"),
        "duplicate_type": candidate("bad", "Bad", "Bad"),
        "empty_purpose": {**candidate("bad", "Bad"), "purpose": " "},
        "zero_version": {**candidate("bad", "Bad"), "version": 0},
        "missing_schema": candidate("bad", "Bad"),
        "missing_example": candidate("bad", "Bad"),
        "wrong_example": candidate("bad", "Bad"),
    }
    del cases["missing_schema"]["messages"][0]["data_schema"]
    del cases["missing_example"]["messages"][0]["example"]
    cases["wrong_example"]["messages"][0]["example"]["result"] = {"value": "wrong"}

    rejected = {}
    for label, invalid in cases.items():
        batch = [candidate("new_ok", "New"), invalid]
        try:
            reply = await domain.request("kernel.registry", "RegisterHandlers", {"handlers": batch}, timeout=5)
        except DomainRequestError as exc:
            reply = {"status": exc.status, "data": exc.data, "message_id": exc.message_id}
        # Snapshot after each attempt while the same process, generation and existing routes are live.
        listing = await domain.request("kernel.registry", "QueryHandlers", {"domain": "contractlab"}, timeout=5)
        rejected[label] = {"receipt": reply, "routes": listing["data"]["routes"],
                           "instances": [h["instance_id"] for h in listing["data"]["handlers"]]}
    return {"rejections": rejected}


asyncio.run(domain.run_async())
