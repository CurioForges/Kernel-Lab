import asyncio

from atelier_sdk import AtelierDomain

domain = AtelierDomain("pathnames")
ALTERNATE = "vfs:////reports/daily.bin"
CANONICAL = "reports/daily.bin"


@domain.handler("roundtrip", {"purpose": "Check ordinary C4 path normalization",
    "version": 1, "messages": [{"message_type": "PathRoundtrip",
    "params_schema": {"const": {}}, "data_schema": {"const": {}},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}]})
async def roundtrip(_):
    with open(ALTERNATE, "wb") as file:
        file.write(b"native path normalization")
    by_name = await domain.get_object(CANONICAL)
    got = []
    for name in (ALTERNATE, "vfs://" + CANONICAL):
        with open(name, "rb") as file:
            got.append(file.read().decode("ascii"))
    listed = (await domain.list_objects())["objects"]
    fields = ("owner", "virtual_path", "size")
    return {"contents": got, "explicit_get": {k: by_name[k] for k in fields},
            "list": [{k: row[k] for k in fields} for row in listed]}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
