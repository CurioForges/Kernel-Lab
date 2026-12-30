"""Synthetic Python SDK registration boundaries."""
import asyncio
import json
import sys

MIB = 1024 * 1024
LIMITS = {"handlers": 128, "types": 32, "name_bytes": 128, "type_bytes": 128, "batch_bytes": MIB}


def size(value):
    return len(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def utf8_label(n):
    return "a" * (n % 2) + "é" * (n // 2)


def message(kind):
    return {"message_type": kind, "params_schema": {"const": {}}, "data_schema": {"const": {}},
            "result_schema": {"const": {}}, "example": {"params": {}, "data": {}, "result": {}}}


def handler(name, messages):
    return {"name": name, "purpose": "Synthetic registration boundary", "version": 1, "messages": messages}


def driver():
    entry = message("Check")
    entry["data_schema"] = {"type": "object"}
    entry["result_schema"] = {"type": "object"}
    return handler("check", [entry])


def make_batch(axis, n):
    if axis == "handlers":
        return [driver()] + [handler(f"slot{i:03}", [message("Probe")]) for i in range(n - 1)]
    if axis == "types":
        return [driver(), handler("boundary", [message(f"Probe{i:02}") for i in range(n)])]
    if axis == "name_bytes":
        return [driver(), handler(utf8_label(n), [message("Probe")])]
    if axis == "type_bytes":
        return [driver(), handler("boundary", [message(utf8_label(n))])]
    if axis != "batch_bytes":
        raise ValueError(axis)
    entry = message("Probe")
    entry["data_schema"] = {"type": "string"}
    entry["example"]["data"] = ""
    batch = [driver(), handler("boundary", [entry])]
    entry["example"]["data"] = "x" * (n - size(batch))
    return batch


def measured(axis, batch):
    if axis == "handlers":
        return len(batch)
    if axis == "types":
        return len(batch[1]["messages"])
    if axis == "name_bytes":
        return len(batch[1]["name"].encode("utf-8"))
    if axis == "type_bytes":
        return len(batch[1]["messages"][0]["message_type"].encode("utf-8"))
    if axis == "batch_bytes":
        return size(batch)
    raise ValueError(axis)


def main():
    from atelier_sdk import AtelierDomain, DomainRequestError

    domain = AtelierDomain(sys.argv[1])
    spec = driver()
    spec.pop("name")

    @domain.handler("check", spec)
    async def check(msg):
        axis = msg.data["axis"]
        batch = make_batch(axis, msg.data["n"])
        try:
            receipt = await domain.request("kernel.registry", "RegisterHandlers",
                                           {"handlers": batch}, timeout=10)
        except DomainRequestError as exc:
            receipt = {"status": exc.status, "data": exc.data, "message_id": exc.message_id}
        result = {"dimension": axis, "measured": measured(axis, batch), "compact_json_bytes": size(batch),
                  "status": receipt["status"], "receipt": receipt["data"]}
        return result

    asyncio.run(domain.run_async())


if __name__ == "__main__":
    main()
