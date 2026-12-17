"""Synthetic JSON Schema registration probes through the real Python SDK."""
import asyncio
import sys

from registration_limits_probe import driver, handler, message, size


def schemas():
    for n in (16383, 16384, 16385):
        schema = {"type": "object", "description": ""}
        schema["description"] = "s" * (n - size(schema))
        assert size(schema) == n
        yield f"bytes_{n}", schema
    for n in (31, 32, 33):
        schema = {"type": "object"}
        for _ in range(n):
            schema = {"allOf": [schema]}
        yield f"depth_{n}", schema
    for n in (511, 512, 513):
        # Root + one definition + 254 reference nodes and 254 expansions + leaf nodes.
        refs = [{"$ref": "#/$defs/item"} for _ in range(254)]
        leaves = [{} for _ in range(n - 510)]
        yield f"nodes_{n}", {"$defs": {"item": {"type": "object"}}, "allOf": refs + leaves}
    yield "local_ref", {"$defs": {"item": {"type": "object"}}, "$ref": "#/$defs/item"}
    yield "recursive_ref", {"$defs": {"item": {"$ref": "#/$defs/item"}}, "$ref": "#/$defs/item"}
    yield "dynamic_ref", {"$dynamicRef": "#item"}
    yield "nested_id", {"allOf": [{"$id": "nested", "type": "object"}]}


def main():
    from atelier_sdk import AtelierDomain, DomainRequestError

    name = sys.argv[1]
    domain = AtelierDomain(name)
    contract = driver()
    contract.pop("name")

    @domain.handler("check", contract)
    async def check(_msg):
        out = []
        for label, schema in schemas():
            route = f"{name}.{label}"
            decl = message("Probe")
            decl["data_schema"] = schema
            try:
                receipt = await domain.request("kernel.registry", "RegisterHandlers",
                                               {"handlers": [handler(label, [decl])]}, timeout=5)
            except DomainRequestError as exc:
                receipt = {"status": exc.status, "data": exc.data}
            listing = await domain.request("kernel.registry", "QueryHandlers",
                                           {"target": route, "view": "directory"}, timeout=5)
            out.append({"label": label, "schema_bytes": size(schema), "status": receipt["status"],
                        "details": receipt["data"], "routes": listing["data"]["routes"]})
        return {"checks": out}

    asyncio.run(domain.run_async())


if __name__ == "__main__":
    main()
