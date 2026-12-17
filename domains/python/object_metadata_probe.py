"""Write ordinary C4 objects, then report public get/list metadata only."""
import asyncio
import sys

from atelier_sdk import AtelierDomain


domain = AtelierDomain(sys.argv[1])
contract = {"purpose": "Read C4 object MIME metadata", "version": 1, "messages": [{
    "message_type": "VerifyMetadata", "params_schema": {"const": {}},
    "data_schema": {"type": "object", "properties": {"variant": {"enum": [0, 1]}},
                    "required": ["variant"], "additionalProperties": False},
    "result_schema": {"type": "object"}, "example": {"params": {}, "data": {"variant": 0}, "result": {}},
}]}


def facts(item):
    return [item[k] for k in ("owner", "virtual_path", "size", "file_type")]


@domain.handler("exercise", contract)
async def exercise(msg):
    content = ("fixture metadata variant %d\n" % msg.data["variant"]).encode("ascii")
    paths = ("sample.txt", "sample.PNG", "sample.c4fixture")
    for path in paths:
        with open("vfs://" + path, "wb") as f:
            f.write(content)
    return {"gets": {path: facts(await domain.get_object(path)) for path in paths},
            "list": [facts(item) for item in (await domain.list_objects())["objects"]]}


async def start():
    domain.enable_file_interception()


asyncio.run(domain.run_async(on_start=start))
